#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""tools/make_release.py on a small build made here: a right one gives the whole folder, and each fault is refused and named."""
import hashlib, io, lzma, os, shutil, struct, subprocess, sys, tarfile, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools")]
import i29_wifi_fw as wifi                                      # noqa: E402

TOOL = os.path.join(ROOT, "tools", "make_release.py")
CHIP = "port/target/linux/lantiq/xrx500/base-files/lib/firmware/lantiq/phy11g_ip_BE.bin"
CODE = bytes(range(256)) * 8                                    # stands for the microcode of the sockets, the only one that is published
OTHER = bytes(range(255, -1, -1)) * 8                           # and for a file of a vendor
WIFI = {"one.bin": b"\5" * 5000, "two.bin": b"\6" * 70}         # and for the Wi-Fi files of the i29
fails = 0

if sys.platform == "win32" or not all(shutil.which(t) for t in ("mksquashfs", "unsquashfs", "zstd", "git")):
    print("  --   git, squashfs-tools and zstd are needed: nothing is tested")
    sys.exit(1 if os.environ.get("CI") else 0)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())


def tarball(path, files):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w") as t:
        for n, d in files.items():
            m = tarfile.TarInfo("x-1/" + n)
            m.size = len(d)
            t.addfile(m, io.BytesIO(d.encode()))
    b = b.getvalue()
    put(path, subprocess.run(["zstd", "-qc"], input=b, capture_output=True, check=True).stdout if path.endswith("zst") else lzma.compress(b))


def commit(top):
    for c in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "t"]):
        subprocess.run(["git", "-C", top, *c], check=True)


def image(kernel, root=b""):
    k = lzma.compress(kernel, lzma.FORMAT_ALONE)
    d = struct.pack(">7I4B32s", 0x27051956, 0, 1, len(k), 0, 0, 0, 5, 5, 2, 3, b"i29") + k
    return d + b"\xff" * (-len(d) % 0x10000) + root if root else d


def cpio(extra=b""):
    return b"".join(b"070701" + b"%08x" % i * 13 + b"file%d\0" % i for i in range(30)) + extra


def packed(extra=b""):
    """as in the image for a start from RAM: the files are packed inside the kernel, which is packed again"""
    return b"kernel" * 900 + b"\x5d\0\0 not a stream" + lzma.compress(cpio(extra), lzma.FORMAT_ALONE) + b"end" * 50


PACKAGES = {"kernel": ("6.12.1~aa-r1", "GPL-2.0-only"), "kmod-x": ("6.12.1-r1", "GPL-2.0-only"), "libc": ("1.2.5-r5", "GPL-3.0-with-GCC-exception"), "libfoo7": ("1.0-r1", "MIT"),
            "bar": ("2025.01.01~abcdef01-r1", "ISC"), "quiet": ("3-r1", "ISC"), "base-files": ("1~aa", "GPL-2.0"), "i29-pro": ("4", "GPL-2.0-only")}
INFO = """Source-Makefile: package/kernel/linux/Makefile
Package: kmod-x
LicenseFiles: COPYING

Source-Makefile: package/foo/Makefile
Package: libfoo
Source: foo-1.0.tar.xz
LicenseFiles: LICENSE
ABI-Version: 7

Source-Makefile: package/bar/Makefile
Package: bar
Source: bar-2025.01.01~abcdef0123456789.tar.zst

Source-Makefile: package/quiet/Makefile
Package: quiet
Source: quiet-3.tar.xz

Source-Makefile: package/libs/toolchain/Makefile
Package: libc

Source-Makefile: package/base-files/Makefile
Package: base-files

Source-Makefile: package/i29-pro/Makefile
Package: i29-pro
"""


def build(top, packages=PACKAGES, info=INFO, root=None, ram=packed(CODE), rescue=cpio(CODE), without=()):
    """a build and its artifact"""
    port, files = os.path.join(top, "b", "port"), {"lib/firmware/regulatory.db": b"free", "lib/firmware/lantiq/phy11g_ip_BE.bin": CODE, "etc/ours": b"1"}
    files["lib/apk/db/installed"] = "\n\n".join("P:%s\nV:%s\n%sF:usr\nR:%s" % (n, v, "L:%s\n" % c if c else "", n) for n, (v, c) in packages.items()).encode()
    for n, d in dict(files, **(root or {})).items():
        put(os.path.join(top, "root", n), d)
    subprocess.run(["mksquashfs", os.path.join(top, "root"), os.path.join(top, "sq"), "-nopad", "-all-root", "-no-progress"], check=True, stdout=subprocess.DEVNULL)
    with open(os.path.join(top, "sq"), "rb") as fh:
        main = wifi.add_metadata(image(b"kernel" * 900, fh.read()), b'{"supported_devices":["tenda,i29-guard"]}')
    put(os.path.join(top, "b", "i29", "ours.c"), "int i29;")
    commit(os.path.join(top, "b", "i29"))
    for n, d in {".gitignore": "/dl\n/tmp\n/bin\n/files\n/feeds\n/.config\n/package/feeds\nprivate-key.pem\n", "version.date": "1700000000\n", "COPYING": "GPL text", "LICENSES/ISC": "ISC text",
                 "package/base-files/Makefile": "a", "package/i29-pro/Makefile": "a", "target/other.fw": b"\1"}.items():
        put(os.path.join(port, n), d)
    put(os.path.join(top, "b", CHIP), CODE)
    put(os.path.join(top, "b", os.path.dirname(os.path.dirname(CHIP)), "wifi_gen6.bin"), OTHER)
    commit(port)
    for n, d in {".config": "CONFIG=y", "private-key.pem": "secret", "tmp/.packageinfo": info, "files/etc/ours": "1", "feeds/luci/a/a.lua": "a", "feeds/luci/a/po/fr.po": "b", "package/patched.patch": "p"}.items():
        put(os.path.join(port, n), d)
    commit(os.path.join(port, "feeds", "luci"))
    os.makedirs(os.path.join(port, "package", "feeds", "luci"))
    os.symlink("../../../feeds/luci/a", os.path.join(port, "package", "feeds", "luci", "a"))
    dl = {"linux-6.12.1.tar.xz": {"a.c": "/* Copyright of file a.c */", "COPYING": "Linux text"}, "foo-1.0.tar.xz": {"LICENSE": "Foo text"}, "musl-1.2.5.tar.xz": {"COPYRIGHT": "musl text"},
          "bar-2025.01.01~abcdef01.tar.zst": {"b.c": "/* Copyright (C) 2025 Bar */\nint b;", "sub/COPYING": "text of a part"}, "quiet-3.tar.xz": {"q.c": "int q;"}}
    for n, f in dl.items():
        if n not in without:
            tarball(os.path.join(port, "dl", n), f)
    images = {"openwrt-tenda_i29-guard-squashfs-sysupgrade.bin": main, "openwrt-tenda_i29-initramfs-kernel.bin": image(ram), "openwrt-tenda_i29-guard-initramfs-kernel.bin": b"not published"}
    for n, d in images.items():
        put(os.path.join(port, "bin", "targets", "lantiq", "xrx500", n), d)
    for n, d in dict(images, **{"rescue/rescue.img": image(b"k" * 999 + rescue), "rescue/rescue-ram.bin": image(b"r" * 999 + rescue), "install/guard.img": b"guard", "install/i29-install": b"tool"}).items():
        p = os.path.join(top, "art", n)
        put(p, d)
        with open(os.path.join(os.path.dirname(p), "SHA256SUMS"), "a", encoding="utf-8") as fh:
            fh.write("%s  %s\n" % (hashlib.sha256(d).hexdigest(), os.path.basename(p)))
    return top


def run(top, *more, out="out", known=CODE):
    r = subprocess.run([sys.executable, TOOL, os.path.join(top, "art"), os.path.join(top, "b"), os.path.join(top, out), "--microcode", hashlib.sha256(known).hexdigest(), *more], capture_output=True, text=True, check=False)
    return r.returncode, r.stdout + r.stderr


def check(what, ok, seen=""):
    global fails
    print("  %s %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        fails += 1
        print(seen)


def refused(what, top, *texts, more=(), says="STOPPED", **how):
    rc, seen = run(top, *more, **how)
    check(what, rc == 1 and says in seen and all(t in seen for t in texts) and not os.path.exists(os.path.join(top, "out")), seen)


def factory(path, files):
    """Tenda's system, as far as this tool reads it"""
    for n, d in files.items():
        put(os.path.join(path, "lib/firmware", n), d)
    subprocess.run(["mksquashfs", path, path + ".bin", "-nopad", "-all-root", "-no-progress"], check=True, stdout=subprocess.DEVNULL)
    return path + ".bin"


def without_licence(n):
    return dict(PACKAGES, **{n: (PACKAGES[n][0], "")})


with tempfile.TemporaryDirectory() as t:
    def p(n):
        return os.path.join(t, n)

    good = build(p("good"))
    rc, seen = run(good)
    check("a right build is accepted", rc == 0 and "READY" in seen, seen)
    name = next((d for d in os.listdir(p("good/out")) if os.path.isdir(p("good/out/" + d))), "") if rc == 0 else ""
    if name:
        def page(n):
            with open(p("good/out/%s/%s" % (name, n)), encoding="utf-8") as fh:
                return fh.read()

        rows = [x for x in page("LICENSES.md").split("\n") if x.startswith("| ")][2 - 1:]
        for row in ("| Linux, with the drivers of the port and our patches | 6.12.1 | GPL-2.0-only | kernel, kmod-x | `port/dl/linux-6.12.1.tar.xz` |", "| foo | 1.0 | MIT | libfoo7 | `port/dl/foo-1.0.tar.xz` |",
                    "| bar | 2025.01.01 | ISC | bar | `port/dl/bar-2025.01.01~abcdef01.tar.zst` |", "| musl | 1.2.5 | MIT | libc | `port/dl/musl-1.2.5.tar.xz` |",
                    "| base-files | 1 | GPL-2.0 | base-files | `port/package/base-files` |", "| i29 Pro | 4 | GPL-2.0-only | i29-pro, the files of the image that no package owns | `i29/` |"):
            check("in the list: " + row.split("|")[1].strip(), row in rows, "\n".join(rows))
        texts = page("LICENSE_TEXTS.txt")
        check("the texts: each file, the notices at the top of a source, the common text", all(x in texts for x in ("Linux text", "Foo text", "musl text", "/* Copyright (C) 2025 Bar */", "ISC text", "GPL text"))
              and "text of a part" not in texts and "of file a.c" not in texts, texts[-900:])
        with tarfile.open(p("good/out/%s-source.tar.gz" % name)) as tar:
            inside = {m.name.split("/", 1)[1]: m for m in tar}
        check("the source is whole", {"i29/ours.c", "port/.config", "port/COPYING", "port/package/patched.patch", "port/files/etc/ours", "port/feeds/luci/a/a.lua", "port/package/feeds/luci/a", "port/dl/linux-6.12.1.tar.xz"} <= set(inside), sorted(inside))
        check("no key, no firmware in the source but the microcode of the sockets", [n for n in inside if ".pem" in n or n.endswith((".fw", ".bin"))] == [CHIP], sorted(inside))
        check("the licences say that it is not free", "One file is not free software" in page("LICENSES.md") and hashlib.sha256(CODE).hexdigest() in page("LICENSES.md"), page("LICENSES.md"))
        check("what is left out is named", "- `%s`" % CHIP not in page("SOURCE.md") and "wifi_gen6.bin`" in page("SOURCE.md") and "- `port/target/other.fw`" in page("SOURCE.md") and "DRAFT" not in page("SOURCE.md"), page("SOURCE.md"))
        with tarfile.open(p("good/out/%s-source.tar.gz" % name)) as tar:
            tar.extractall(p("again"), filter="data")
        there, copy = p("good/b/port"), p("again/%s-source/port" % name)

        def asked(top, *q):
            return subprocess.run(["git", "-C", top, *q], capture_output=True, text=True, check=False).stdout
        for d, *q in (("package/base-files", "log", "-1", "--format=%H %ct", "."), ("package/base-files", "rev-list", "--count", "HEAD", "."),
                      ("feeds/luci/a", "log", "-1", "--format=%ct %h", "--abbrev=7", "--", ".", ":(exclude)po"), ("feeds/luci/a", "log", "-1", "--format=%ct %h", "--abbrev=7", "--", "po")):
            got = [asked(os.path.join(top, d), *q) for top in (copy, there)]
            check("OpenWrt reads the same in the archive: git %s in %s %s" % (q[0], d, q[-1]), got[0] == got[1] != "", got)
        for d in (copy, copy + "/feeds/luci"):
            seen = subprocess.run(["git", "-C", d, "for-each-ref"], capture_output=True, text=True, check=False)
            check("git finds nothing wrong in it", seen.returncode == 0 and not seen.stderr, seen.stderr)
        check("two repositories, not one", asked(copy, "rev-parse", "HEAD") != asked(copy + "/feeds/luci", "rev-parse", "HEAD"))
        check("a package that is not in the commit has no date there, as in the build", subprocess.run(["git", "-C", copy, "log", "-1", "--format=%ct", "package/patched.patch"], capture_output=True, check=True).stdout == b"")
        check("the content of the files is not in it", subprocess.run(["git", "-C", copy, "cat-file", "-e", "HEAD:target/other.fw"], capture_output=True, check=False).returncode != 0
              and subprocess.run(["git", "-C", there, "cat-file", "-e", "HEAD:target/other.fw"], capture_output=True, check=False).returncode == 0)
        r = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=p("good/out"), capture_output=True, text=True, check=False)
        check("the checksums are right", r.returncode == 0, r.stdout + r.stderr)
        check("only what others need is published", sorted(f for _, _, fs in os.walk(p("good/out/" + name)) for f in fs if f.endswith((".bin", ".img")))
              == ["guard.img", "openwrt-tenda_i29-guard-squashfs-sysupgrade.bin", "openwrt-tenda_i29-initramfs-kernel.bin", "rescue-ram.bin", "rescue.img"], os.listdir(p("good/out/" + name)))
        run(good, out="again")
        with open(p("good/out/SHA256SUMS"), encoding="utf-8") as x, open(p("good/again/SHA256SUMS"), encoding="utf-8") as y:
            check("made twice, the same bytes", x.read() == y.read())
    put(p("wifi.sha256"), "".join("%s  %s\n" % (hashlib.sha256(d).hexdigest(), n) for n, d in WIFI.items()))

    def whole(files, name="tenda", licence=b"Intel text"):
        return ("--wifi", factory(p(name), files), "--wifi-list", p("wifi.sha256"), "--wifi-licence", hashlib.sha256(licence).hexdigest())
    asked_for = whole(dict(WIFI, LICENSE=b"Intel text", **{"other.bin": OTHER}))
    if name:
        check("no word of the Wi-Fi files when they are not asked for", "WIFI_LICENSE" not in page("LICENSES.md") + page("SOURCE.md") and "WIFI_LICENSE.txt" not in os.listdir(p("good/out/" + name)))
        rc, seen = run(good, *asked_for, out="whole")
        check("with the Wi-Fi files: accepted", rc == 0 and "READY" in seen, seen)
        top = p("good/whole/" + name)

        def data(n):
            with open(os.path.join(top, n), "rb") as fh:
                return fh.read()
        extra = sorted(set(os.listdir(top)) - set(os.listdir(p("good/out/" + name))))
        check("two files more, the image and the licence", extra == ["WIFI_LICENSE.txt", name + ".bin"] and data("WIFI_LICENSE.txt") == b"Intel text", extra)
        body, meta = wifi.split_metadata(data(name + ".bin"))
        put(p("whole.sq"), body[body.index(b"hsqs"):])
        subprocess.run(["unsquashfs", "-no-progress", "-d", p("whole.root"), p("whole.sq")], stdout=subprocess.DEVNULL, check=False)
        got = {}
        for n in os.listdir(p("whole.root/lib/firmware")):
            if os.path.isfile(p("whole.root/lib/firmware/" + n)):
                with open(p("whole.root/lib/firmware/" + n), "rb") as fh:
                    got[n] = fh.read()
        check("the image has these files and no other of Tenda's, and says so to the i29", got == dict(WIFI, **{"regulatory.db": b"free"}) and wifi.MARK.encode() in meta, sorted(got))
        plain = "openwrt-tenda_i29-guard-squashfs-sysupgrade.bin"
        with open(p("good/out/%s/%s" % (name, plain)), "rb") as fh:
            check("the image without them stays beside it, as it was built", fh.read() == data(plain) and wifi.MARK.encode() not in data(plain))
        check("both pages say which image has them", name + ".bin" in data("LICENSES.md").decode() and "](WIFI_LICENSE.txt)" in data("LICENSES.md").decode() and "`%s` is the image `%s`" % (name + ".bin", plain) in data("SOURCE.md").decode(),
              data("LICENSES.md").decode())
        with tarfile.open(p("good/whole/%s-source.tar.gz" % name)) as tar:
            check("they are not in the source", [m.name for m in tar if m.name.endswith((*WIFI, "LICENSE", "other.bin"))] == [])
        for d in (p("good/whole"), top):
            r = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=d, capture_output=True, text=True, check=False)
            check("the checksums are right in " + os.path.basename(d), r.returncode == 0, r.stdout + r.stderr)
        check("and name the two files", all("  %s\n" % n in data("SHA256SUMS").decode() for n in extra), data("SHA256SUMS").decode())
    check("a folder that is not empty", "is not empty" in run(good)[1])
    build(p("repo/x"))
    commit(p("repo"))
    refused("an output inside a git repository", p("repo/x"), "inside a git repository")
    put(p("good/b/i29/ours.c"), "int changed;")
    shutil.rmtree(p("good/out"))
    refused("a source with changes that are in no commit", good, "in no commit")

    bad = build(p("other"))
    put(p("other/b/port/bin/targets/lantiq/xrx500/openwrt-tenda_i29-guard-squashfs-sysupgrade.bin"), b"another build")
    refused("images of another build", bad, "this is not its source")
    refused("a vendor's file in the main image", build(p("v1"), root={"lib/firmware/lantiq/phy.bin": OTHER}), "vendor's file: lib/firmware/lantiq/phy.bin, in the main image")
    refused("in the image for RAM, packed twice", build(p("v2"), ram=packed(CODE + OTHER)), "vendor's file: lib/firmware/wifi_gen6.bin, in openwrt-tenda_i29-initramfs-kernel.bin")
    refused("another microcode under the same name", build(p("v5")), "vendor's file: lib/firmware/lantiq/phy11g_ip_BE.bin, in the main image", "phy11g_ip_BE.bin, in rescue.img", known=OTHER)
    refused("an image for RAM without the microcode: no network", build(p("v6"), ram=packed()), "initramfs-kernel.bin: the microcode of the sockets is not in it")
    refused("a rescue system without it", build(p("v7"), rescue=cpio()), "rescue.img: the microcode of the sockets is not in it")
    v3 = build(p("v3"), rescue=cpio(CODE + OTHER))
    refused("in the rescue system", v3, "wifi_gen6.bin, in rescue.img", "wifi_gen6.bin, in rescue-ram.bin")
    rc, seen = run(v3, "--draft")
    pages = [os.path.join(w, f) for w, _, fs in os.walk(p("v3/out")) for f in fs if f in ("SOURCE.md", "LICENSES.md")]
    check("--draft goes on, and both pages say that it must not be published", rc == 0 and "DRAFT" in seen and "READY" not in seen and len(pages) == 2
          and all("Never publish this folder" in open(x, encoding="utf-8").read() for x in pages), seen)
    v8 = build(p("v8"))
    for what, files, says, text in (("the Wi-Fi files without their licence", WIFI, "STOPPED", "the licence of the Wi-Fi files is not there"),
                                    ("with another licence", dict(WIFI, LICENSE=b"other text"), "STOPPED", "is not the known one"),
                                    ("one Wi-Fi file missing", {"one.bin": WIFI["one.bin"], "LICENSE": b"Intel text"}, "ERROR", "two.bin is missing"),
                                    ("one Wi-Fi file changed", dict(WIFI, LICENSE=b"Intel text", **{"two.bin": b"other"}), "ERROR", "two.bin")):
        refused(what, v8, text, more=whole(files, name=what.replace(" ", "-")), says=says)
    refused("an image where more than these files changes", build(p("v9"), root={"lib/firmware/fw_gen6.bin": OTHER}), "other changes than the nine files: lib/firmware/fw_gen6.bin", more=("--draft", *asked_for))
    refused("an image whose files cannot be read is not said to be clean", build(p("v4"), ram=b"kernel" * 900), "its files cannot be read")
    refused("a package without licence", build(p("l1"), packages=without_licence("bar")), "bar: no licence")
    refused("a package that the build does not know", build(p("l2"), packages=dict(PACKAGES, strange=("1", "MIT"))), "strange: the build does not know this package")
    refused("a source that is not there", build(p("l3"), without=("foo-1.0.tar.xz",)), "libfoo7: its source is not in the build")
    refused("a licence file that is not in the source", build(p("l4"), info=INFO.replace("LicenseFiles: LICENSE", "LicenseFiles: LICENCE")), "no LICENCE in it")
    refused("no text, no notice, and a licence without a common text", build(p("l5"), packages=dict(PACKAGES, quiet=("3-r1", "Odd-1.0"))), "quiet: neither a licence text nor a copyright notice")

print("%d FAIL" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)
