#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The folder of a release, for other people: the images, their licences, and their whole source beside them (A16). Publishes nothing.

  make_release.py ARTIFACT BUILD OUTPUT [--wifi FACTORY] [--draft]

ARTIFACT  the unzipped artifact xrx500-6.12-i29-trim-research of a green run: the images that are published
BUILD     the folder of tools/build_like_ci.py for the same commit: it gives the source and the licences. The main image and the
          image for a start from RAM must be the same bytes there: this is what proves that the source is the one of the images
OUTPUT    a new folder, outside any git repository:
            i29-pro-COMMIT/                 the images, their checksums, SOURCE.md, LICENSES.md, LICENSE_TEXTS.txt
            i29-pro-COMMIT-source.tar.gz    this repository, the port as it was built, its feeds, every archive that the build used
            SHA256SUMS
FACTORY   Tenda's official firmware file. With it the folder also has i29-pro-COMMIT.bin: the main image complete with the nine Wi-Fi
          files of the i29 (tools/i29_wifi_fw.py), and their licence, WIFI_LICENSE.txt. Nothing else of Tenda's goes in

It stops at a file of Tenda, Intel or MaxLinear in an image, a package without licence or without source, and a source that is not
the one of the images. --draft goes on after the first of the three, and writes in the folder that it must not be published.
One file of Intel is published, by the maintainer's decision of 2026-12-25 (A13): the microcode of the two sockets, known by its
checksum. It must be in each image, or the network does not start; LICENSES.md says what it is. The nine Wi-Fi files may be published
too, in that one image (A60, 2026-12-31): they are known by their checksums, and so is their licence.
Linux, with git, squashfs-tools and zstd.
"""
import argparse, gzip, hashlib, io, lzma, os, re, shutil, subprocess, sys, tarfile, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, "tools")]
import compare_builds                                           # noqa: E402
import i29_prepare_install as prepare                           # noqa: E402
import i29_wifi_fw as wifi                                      # noqa: E402

GITHUB = "https://github.com/morgeek/tenda-i29-OpenWRT"
TARGET = "bin/targets/lantiq/xrx500"
FIRMWARE = "target/linux/lantiq/xrx500/base-files/lib/firmware"
MICROCODE = "lantiq/phy11g_ip_BE.bin"
MICROCODE_SHA = "d8269703afd369c28a6aeeb65d2751334e38e2228816eda0bdb11c2475b0df33"
WIFI_LICENCE_SHA = "eeb150c6860421c3318e502a096740a314f62865813f9499458aaff85e3140c7"  # lib/firmware/LICENSE of Tenda's system
CPIO = b"070701"                                                # each file of a file system that starts from RAM
OURS = {"regulatory.db"}                                        # lib/firmware: what comes from a free project, with its package
BLOB = re.compile(r"\.(bin|fw|img|hex)$")                       # firmware of other devices in the port: not a source of these images
TITLE = re.compile(r"^(COPYING|COPYRIGHT|LICEN[CS]E|NOTICE)([._-].*)?$", re.I)
# The C library and those of the compiler are packed together by OpenWrt, under one licence that is not musl's
LIBC = {"libc": ("musl-", "MIT", ["COPYRIGHT"]), "libpthread": ("musl-", "MIT", ["COPYRIGHT"]), "librt": ("musl-", "MIT", ["COPYRIGHT"]),
        "libgcc": ("gcc-", "GPL-3.0-with-GCC-exception", ["COPYING3", "COPYING.RUNTIME"]), "libatomic": ("gcc-", "GPL-3.0-with-GCC-exception", ["COPYING3", "COPYING.RUNTIME"])}


def die(text):
    sys.exit("STOPPED: " + text)


def git(top, *args):
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", top, *args], capture_output=True, check=False)
    if r.returncode:
        die("git %s in %s: %s" % (args[0], top, r.stderr.decode(errors="replace").strip()))
    return r.stdout


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def text(path):
    return read(path).decode("utf-8", "replace")


def installed(db):
    """the packages of an image, from its own database: name -> version, licence, files"""
    r = {}
    for block in db.split("\n\n"):
        e = {"files": []}
        for line in block.split("\n"):
            if line[1:2] == ":":
                k, v = line[0], line[2:]
                if k == "F":
                    folder = v
                elif k == "R":
                    e["files"].append((folder + "/" + v).lstrip("/"))
                elif k in "PVL":
                    e[k] = v
        if "P" in e:
            r[e["P"]] = e
    return r


def known(info):
    """what the build knows of each package, by the name that it has in an image"""
    r, make = {}, ""
    e = {}
    for line in info.split("\n"):
        k, _, v = line.partition(": ")
        if k == "Source-Makefile":
            make = v
        elif k == "Package":
            e = {"Package": v, "Makefile": make}
            r[v] = e
        elif re.match(r"[A-Z][A-Za-z-]*$", k):
            e.setdefault(k, v)
    r.update({n + e["ABI-Version"]: e for n, e in list(r.items()) if e.get("ABI-Version")})
    return r


def archive(name, dl):
    """the file of dl/ for a source: OpenWrt shortens the commit in its name"""
    short = re.sub(r"~([0-9a-f]{8})[0-9a-f]+", r"~\1", name)
    return name if name in dl else short if short in dl else None


def notices(path, wanted):
    """the licence texts of a source archive; without any, the copyright notices at the top of its files"""
    texts, heads, p = {}, [], None
    try:
        if path.endswith(".zst"):
            p = subprocess.Popen(["zstd", "-dcq", path], stdout=subprocess.PIPE)
            tar = tarfile.open(fileobj=p.stdout, mode="r|")
        else:
            tar = tarfile.open(path, "r|*")
        for m in tar:
            name = m.name.split("/", 1)[-1] if "/" in m.name else m.name
            if not m.isfile():
                continue
            if name in wanted or (not wanted and "/" not in name and TITLE.match(name)):
                texts[name] = tar.extractfile(m).read().decode("utf-8", "replace").strip()
                if wanted and len(texts) == len(wanted):
                    break
            elif not wanted and not texts and re.search(r"\.(c|h|uc|lua|sh)$", name):
                c = re.match(r"\s*/\*.*?\*/", tar.extractfile(m).read(6000).decode("utf-8", "replace"), re.S)
                if c and "opyright" in c.group(0) and c.group(0).strip() not in heads:
                    heads.append(c.group(0).strip())
    finally:
        if p:
            p.stdout.close()
            p.wait()
    missing = [w for w in wanted if w not in texts]
    if missing:
        die("%s: no %s in it" % (os.path.basename(path), ", ".join(missing)))
    return "\n\n".join(texts[n] for n in sorted(texts)) or "\n\n".join(heads)


def layers(path):
    """what the kernel of an image holds once unpacked, with the file system that starts from RAM, packed a second time or not"""
    k = compare_builds.split(read(path)).get("kernel", b"")
    k = compare_builds.kernel(k) or k
    r = [k]
    for m in re.finditer(rb"[\x5d\x6d]\0\0.{2}(\xff{8}|.{4}\0{4})", k, re.S):
        try:
            d = lzma.LZMADecompressor(lzma.FORMAT_ALONE).decompress(k[m.start():], 64 << 20)
        except lzma.LZMAError:
            continue
        if CPIO in d:
            r.append(d)
    return r


def vendor(images, build, tree, sums, given):
    """the files of Tenda, Intel or MaxLinear in the images, and the images that hold the one that is published"""
    found, having = [], set()
    top = os.path.join(tree, "lib", "firmware")
    for where, _, names in os.walk(tree):
        for n in names:
            p = os.path.join(where, n)
            rel = os.path.relpath(p, tree).replace(os.sep, "/")
            if rel == "lib/firmware/" + MICROCODE and prepare.digest(p) == given:
                having.add("main")
            elif os.path.isfile(p) and not os.path.islink(p) and (prepare.digest(p) in sums or (where.startswith(top) and os.path.relpath(p, top).replace(os.sep, "/") not in OURS)):
                found.append("%s, in the main image" % rel)
    # An image that starts from RAM holds its files unpacked behind the kernel: look for what the port has
    here = os.path.join(build, "port", FIRMWARE)
    for what in ("ram", "rescue", "trial"):
        inside = layers(images[what])
        if not any(d.count(CPIO) > 20 for d in inside):
            die("%s: its files cannot be read, so a vendor's file in it would not be seen" % images[what])
        for where, _, names in os.walk(here):
            for n in sorted(names):
                p = os.path.join(where, n)
                d, rel = read(p), os.path.relpath(p, here).replace(os.sep, "/")
                if not d or not any(d in x for x in inside):
                    continue
                if rel == MICROCODE and prepare.digest(p) == given:
                    having.add(what)
                else:
                    found.append("lib/firmware/%s, in %s" % (rel, os.path.basename(images[what])))
    return found, having


def unpack(image, tree):
    """the root file system of an image, as files"""
    with tempfile.TemporaryDirectory() as t:
        root = os.path.join(t, "root.sqfs")
        with open(root, "wb") as fh:
            fh.write(compare_builds.split(image).get("root filesystem", b""))
        return subprocess.run(["unsquashfs", "-no-progress", "-d", tree, root], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False).returncode in (0, 2)


def complete(main_image, tree, factory, listing, licence_sha):
    """the main image with the nine Wi-Fi files, and their licence. Read again: these nine and nothing else have changed"""
    files = wifi.firmware(factory, listing)
    licence = wifi.member(factory, "LICENSE")
    if licence is None or hashlib.sha256(licence).hexdigest() != licence_sha:
        die("%s: the licence of the Wi-Fi files is not there, or is not the known one: they are not published without it" % factory)
    image = wifi.make_image(read(main_image), files)

    def seen(top):
        return {os.path.relpath(p, top).replace(os.sep, "/"): "-> " + os.readlink(p) if os.path.islink(p) else prepare.digest(p)
                for p in (os.path.join(w, n) for w, _, names in os.walk(top) for n in names) if os.path.islink(p) or os.path.isfile(p)}
    with tempfile.TemporaryDirectory() as t:
        if not unpack(image, os.path.join(t, "root")):
            die("no root filesystem can be read in the complete image")
        want = dict(seen(tree), **{"lib/firmware/" + n: hashlib.sha256(d).hexdigest() for n, d in files.items()})
        got = seen(os.path.join(t, "root"))
    if got != want:
        die("the complete image has other changes than the nine files: " + ", ".join(sorted(n for n in set(got) | set(want) if got.get(n) != want.get(n))[:9]))
    return image, licence


def history(port):
    """The one commit that a repository was cloned with, and its folders without what is in the files. OpenWrt reads there the date of
    its packages and the version of base-files, and LuCI the version of its own: without it, an image has other bytes"""
    head = git(port, "rev-parse", "HEAD").decode().strip()
    trees = [head, git(port, "rev-parse", head + "^{tree}").decode().strip()]
    trees += [line.split("\t")[0].split()[2] for line in git(port, "ls-tree", "-r", "-d", "-t", head).decode().splitlines()]
    with tempfile.TemporaryDirectory() as t:
        pack = subprocess.run(["git", "-c", "safe.directory=*", "-C", port, "pack-objects", "-q", "--stdout", "--no-reuse-delta", "--no-reuse-object", "--window=0", "--threads=1"],
                              input="\n".join(sorted(set(trees))).encode(), capture_output=True, check=True).stdout
        subprocess.run(["git", "init", "-q", "--bare", t], check=True)
        subprocess.run(["git", "-C", t, "index-pack", "--stdin"], input=pack, stdout=subprocess.DEVNULL, check=True)
        packs = os.path.join(t, "objects", "pack")
        r = {"objects/pack/" + f: read(os.path.join(packs, f)) for f in sorted(os.listdir(packs)) if f.endswith((".pack", ".idx"))}
    r.update({"HEAD": head.encode() + b"\n", "shallow": head.encode() + b"\n", "config": b"[core]\n\trepositoryformatversion = 0\n\tbare = false\n", "description": b"One commit, without the content of its files (SOURCE.md)\n", "refs": None})
    return r


def source(out, name, build, commit, given):
    """the archive of the source. Same order, owner and date each time: made twice, it is the same file"""
    port, i29 = os.path.join(build, "port"), os.path.join(build, "i29")
    date = int(text(os.path.join(port, "version.date")).split()[0])
    left = []
    with open(out, "wb") as raw, gzip.GzipFile("", "wb", 6, raw, date) as gz, tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        def add(info, data=None):
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            info.mtime = date
            info.pax_headers = {}
            tar.addfile(info, data)

        with tarfile.open(fileobj=io.BytesIO(git(i29, "archive", "--format=tar", commit))) as ours:
            for m in ours:
                m.name = "%s/i29/%s" % (name, m.name)
                add(m, ours.extractfile(m) if m.isfile() else None)
        for repo in ["."] + sorted("feeds/" + f for f in os.listdir(os.path.join(port, "feeds")) if os.path.isdir(os.path.join(port, "feeds", f, ".git"))):
            for n, d in sorted(history(os.path.join(port, repo)).items()):
                m = tarfile.TarInfo(os.path.normpath("%s/port/%s/.git/%s" % (name, repo, n)).replace(os.sep, "/"))
                m.type, m.mode, m.size = (tarfile.DIRTYPE, 0o755, 0) if d is None else (tarfile.REGTYPE, 0o644, len(d))
                add(m, io.BytesIO(d or b""))
        files = [f for f in git(port, "ls-files", "-coz", "--exclude-standard").decode().split("\0") if f]
        for folder in ("files", "package/feeds", "feeds", "dl"):
            for where, dirs, names in os.walk(os.path.join(port, folder)):
                dirs[:] = sorted(d for d in dirs if d != ".git" and not d.endswith(".tmp"))
                files += [os.path.relpath(os.path.join(where, f), port).replace(os.sep, "/") for f in names + [d for d in dirs if os.path.islink(os.path.join(where, d))]]
        for f in sorted(set(files) | {".config"}):
            p = os.path.join(port, f)
            if not os.path.lexists(p):
                continue                                        # taken out by our patches
            ours = f == FIRMWARE + "/" + MICROCODE and prepare.digest(p) == given
            if not ours and (BLOB.search(f) and not f.startswith("dl/") or f.startswith(FIRMWARE + "/")):
                left.append(f)
                continue
            m = tar.gettarinfo(p, "%s/port/%s" % (name, f))
            m.type, m.linkname = (tarfile.REGTYPE, "") if m.islnk() else (m.type, m.linkname)
            if m.isfile():
                m.size = os.path.getsize(p)
                with open(p, "rb") as fh:
                    add(m, fh)
            else:
                add(m)
    return left


def licences(build, db, tree):
    """the rows of LICENSES.md, the texts, and what is wrong"""
    port = os.path.join(build, "port")
    dl = set(os.listdir(os.path.join(port, "dl")))
    info = known(text(os.path.join(port, "tmp", ".packageinfo")))
    kernel = next((d for d in sorted(dl) if d == "linux-%s.tar.xz" % db["kernel"]["V"].split("~")[0]), None)
    rows, wrong, texts = {}, [], {}
    for n, e in sorted(db.items()):
        licence, make = e.get("L", "").strip(), info.get(n, {}).get("Makefile", "")
        base = next((k for k in LIBC if re.fullmatch(k + r"[\d.]*", n)), None)
        wanted = info.get(n, {}).get("LicenseFiles", "").split()
        if n == "kernel" or make == "package/kernel/linux/Makefile":
            src, wanted, project = kernel, ["COPYING"], "Linux, with the drivers of the port and our patches"
        elif base:
            start, licence, wanted = LIBC[base]
            src = next((d for d in sorted(dl) if d.startswith(start)), None)
            project = {"musl-": "musl", "gcc-": "GCC, its libraries"}[start]
        elif n not in info:
            wrong.append("%s: the build does not know this package. Is it the build of these images?" % n)
            continue
        elif info[n].get("Source"):
            src = archive(info[n]["Source"], dl)
            project = re.split(r"[-_]\d", info[n]["Source"])[0]
        else:
            src = "i29/" if n.startswith("i29-") else "port/" + os.path.dirname(make)
            project = "i29 Pro" if n.startswith("i29-") else n
            if not os.path.isdir(os.path.join(port, os.path.dirname(make))):
                src = None
        if not licence:
            wrong.append("%s: no licence" % n)
        if not src:
            wrong.append("%s: its source is not in the build" % n)
            continue
        row = rows.setdefault((project, src), {"L": set(), "P": [], "V": set(), "W": wanted})
        row["L"].add(licence)
        row["P"].append(n)
        row["V"].add(re.sub(r"-r\d+$", "", e["V"]).split("~")[0])
    rows.setdefault(("i29 Pro", "i29/"), {"L": {"GPL-2.0-only"}, "P": [], "V": set(), "W": []})
    owned = {f for e in db.values() for f in e["files"]}
    rows[("i29 Pro", "i29/")]["P"].append("the files of the image that no package owns" if any(
        os.path.relpath(os.path.join(w, f), tree).replace(os.sep, "/") not in owned for w, _, fs in os.walk(tree) for f in fs) else "")
    for (project, src), row in sorted(rows.items(), key=lambda x: (x[0][0].lower(), x[0][1])):
        if src in dl:
            t = notices(os.path.join(port, "dl", src), row["W"])
        elif project == "i29 Pro":
            t = text(os.path.join(REPO, "LICENSE"))
        else:
            luci = os.path.join(port, "feeds", "luci", "LICENSE")
            t = text(luci if "/feeds/luci/" in src else os.path.join(port, "COPYING"))
        if not t.strip():                                       # a small project of OpenWrt: only its package names a licence
            names = [os.path.join(port, "LICENSES", re.sub(r"-(only|or-later)$|\+$", "", x)) for x in " ".join(sorted(row["L"])).split()]
            if not all(os.path.isfile(x) for x in names):
                wrong.append("%s: neither a licence text nor a copyright notice in %s" % (project, src))
                continue
            t = "\n\n".join(text(x) for x in names)
        texts.setdefault(t.strip(), []).append(project)
    return rows, texts, wrong


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("artifact", "build", "output"):
        a.add_argument(n)
    a.add_argument("--draft", action="store_true", help="go on with a vendor's file in an image: to try the folder, not to publish it")
    a.add_argument("--wifi", metavar="FACTORY", help="Tenda's official firmware: also make the image complete with the nine Wi-Fi files, with their licence")
    a.add_argument("--wifi-list", default=wifi.LIST, help=argparse.SUPPRESS)            # tests
    a.add_argument("--wifi-licence", default=WIFI_LICENCE_SHA, help=argparse.SUPPRESS)  # tests
    a.add_argument("--microcode", default=MICROCODE_SHA, help=argparse.SUPPRESS)        # tests
    o = a.parse_args()
    out, build = os.path.abspath(o.output), os.path.abspath(o.build)
    if prepare.in_git(out):
        die("%s is inside a git repository: images never go there" % out)
    if os.path.exists(out) and os.listdir(out):
        die("%s is not empty: give a new folder" % out)
    for t in ("git", "unsquashfs", "zstd"):
        if not shutil.which(t):
            die("%s is not installed" % t)
    images = prepare.find(o.artifact)
    commit = git(os.path.join(build, "i29"), "rev-parse", "HEAD").decode().strip()
    if git(os.path.join(build, "i29"), "status", "--porcelain", "--untracked-files=no").strip():
        die("%s/i29 has changes that are in no commit" % o.build)
    made = os.path.join(build, "port", TARGET)
    for what in ("main", "ram"):
        twin = [os.path.join(made, f) for f in (os.listdir(made) if os.path.isdir(made) else []) if f.endswith(prepare.WANTED[what])]
        if len(twin) != 1 or prepare.digest(twin[0]) != prepare.digest(images[what]):
            die("%s is not the one of %s, built from %s: this is not its source. tools/compare_builds.py says what differs" % (os.path.basename(images[what]), o.build, commit[:7]))
    with open(os.path.join(REPO, "research", "kernel-6.12", "wave600-gen6b", "firmware-i29.sha256"), encoding="utf-8") as fh:
        sums = {line.split()[0] for line in fh if not line.startswith("#")}
    name = "i29-pro-" + commit[:7]
    with tempfile.TemporaryDirectory() as t:
        tree = os.path.join(t, "root")
        if not unpack(read(images["main"]), tree):
            die("no root filesystem can be read in %s" % images["main"])
        found, having = vendor(images, build, tree, sums, o.microcode)
        for f in found:
            print("vendor's file: " + f)
        if found and not o.draft:
            die("an image with a vendor's file is not published (AGENTS.md, rule 1)")
        for what in ("main", "ram", "rescue", "trial"):
            if what not in having and not found:
                die("%s: the microcode of the sockets is not in it, or is not the known one: its network would not start" % images[what])
        whole, wifi_text = complete(images["main"], tree, o.wifi, o.wifi_list, o.wifi_licence) if o.wifi else (None, None)
        rows, texts, wrong = licences(build, installed(text(os.path.join(tree, "lib", "apk", "db", "installed"))), tree)
    if wrong:
        die("the list of the licences is not complete:\n  " + "\n  ".join(wrong))
    top = os.path.join(out, name)
    os.makedirs(top)
    try:
        for what, path in images.items():
            folder = os.path.join(top, {"rescue": "rescue", "trial": "rescue", "guard": "install", "installer": "install"}.get(what, ""))
            os.makedirs(folder, exist_ok=True)
            shutil.copyfile(path, os.path.join(folder, os.path.basename(path)))
            with open(os.path.join(folder, "SHA256SUMS"), "a", encoding="utf-8") as fh:
                fh.write("%s  %s\n" % (prepare.digest(path), os.path.basename(path)))
        if whole:
            for f, d in ((name + ".bin", whole), ("WIFI_LICENSE.txt", wifi_text)):
                with open(os.path.join(top, f), "wb") as fh:
                    fh.write(d)
                with open(os.path.join(top, "SHA256SUMS"), "a", encoding="utf-8") as fh:
                    fh.write("%s  %s\n" % (hashlib.sha256(d).hexdigest(), f))
        left = source(os.path.join(out, name + "-source.tar.gz"), name + "-source", build, commit, o.microcode)
        warning = "**DRAFT. Never publish this folder:** an image holds a file of a vendor (%s).\n\n" % "; ".join(found) if found else ""
        port = git(os.path.join(build, "port"), "log", "-1", "--format=%H").decode().strip()
        with open(os.path.join(top, "SOURCE.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(SOURCE.format(warning=warning, name=name, short=commit[:7], commit=commit, port=port, github=GITHUB, firmware=FIRMWARE, microcode=MICROCODE, left="\n".join("- `port/%s`" % f for f in left), whole=WHOLE_SOURCE.format(name=name, image=os.path.basename(images["main"])) if whole else ""))
        with open(os.path.join(top, "LICENSES.md"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(LICENSES.format(warning=warning, name=name, microcode=MICROCODE, sha=o.microcode, whole=WHOLE_LICENCE.format(name=name) if whole else ""))
            for (project, src), r in sorted(rows.items(), key=lambda x: (x[0][0].lower(), x[0][1])):
                where = "`%s`" % src if src.startswith(("i29/", "port/")) else "`port/dl/%s`" % src
                fh.write("| %s | %s | %s | %s | %s |\n" % (project, ", ".join(sorted(r["V"])) or "-", ", ".join(sorted(r["L"])), ", ".join(p for p in r["P"] if p), where))
        with open(os.path.join(top, "LICENSE_TEXTS.txt"), "w", encoding="utf-8", newline="\n") as fh:
            for body, who in sorted(texts.items(), key=lambda x: x[1][0].lower()):
                fh.write("%s\n%s\n%s\n\n%s\n\n\n" % ("=" * 78, ", ".join(who), "=" * 78, body))
        with open(os.path.join(out, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as fh:
            for where, _, names in sorted(os.walk(out)):
                for f in sorted(names):
                    p = os.path.join(where, f)
                    if f != "SHA256SUMS":
                        fh.write("%s  %s\n" % (prepare.digest(p), os.path.relpath(p, out).replace(os.sep, "/")))
    except BaseException:
        shutil.rmtree(top, ignore_errors=True)
        raise
    print("%d programs, %d packages, %d licence texts; %d files of the port left out of the source (SOURCE.md names them)" % (len(rows), sum(len(r["P"]) for r in rows.values()), len(texts), len(left)))
    print(("DRAFT, not to be published: " if found else "READY: ") + out)
    return 0


LICENSES = """# Licences of the programs in {name}

{warning}i29 Pro is an independent project based on [OpenWrt](https://openwrt.org/). It is not made or endorsed by the OpenWrt project.

The images are made of the programs below, each under its own licence, without any warranty. The texts are in `LICENSE_TEXTS.txt`. The source of all of them is in `{name}-source.tar.gz`,
in the same place as this folder: the last column says where in it ([`SOURCE.md`](SOURCE.md)).

The rescue system (`rescue/`) holds Linux, busybox, dropbear and musl of this list. The boot guard and the installer (`install/`) are our own code alone.

**One file is not free software, and no licence below covers it:** `lib/firmware/{microcode}`, the microcode of the two network sockets, in the images and in the rescue system
(SHA-256 `{sha}`). It is Intel's (formerly Lantiq), unchanged, without source: the file that Tenda ships in every i29. Without it no socket works.

{whole}| Program | Version | Licence | Packages in the image | Source |
|---|---|---|---|---|
"""

WHOLE_LICENCE = """**Nine more files that are not free software are in `{name}.bin` only**, in `lib/firmware/`: the firmware of the i29's Wi-Fi chip, without source, unchanged, as Tenda ships it in
every i29 (names and SHA-256: `i29/research/kernel-6.12/wave600-gen6b/firmware-i29.sha256` in the source). They are under Intel's licence, [`WIFI_LICENSE.txt`](WIFI_LICENSE.txt), which comes with them: it allows their use on a
product with an Intel chip only, and forbids to take them apart. **If you do not accept it, do not use `{name}.bin`**: the other images do not have these files.

"""

WHOLE_SOURCE = """`{name}.bin` is the image `{image}` of this folder with the nine Wi-Fi files, added without a new build:
`python3 tools/i29_wifi_fw.py image FACTORY.bin {image} OUT.bin`, with Tenda's official firmware. Their source is not public.

"""

SOURCE = """# Source of {name}

{warning}Everything that these images are made of is in `{name}-source.tar.gz`, beside this folder:

| In the archive | What |
|---|---|
| `i29/` | This project at commit [`{short}`]({github}/tree/{commit}): patches, drivers, page, tools, build scripts |
| `port/` | The OpenWrt port at commit `{port}` with these patches applied, its settings (`.config`) and the package feeds, as they were built |
| `port/.git/`, `port/feeds/*/.git/` | The date and the lists of files of the commits used, nothing else: OpenWrt dates its packages with them |
| `port/dl/` | The archives of every program, as their authors published them |

{whole}## Build the same image

With the network, on Linux, as an ordinary user, with 25 GB free. The result has the same bytes:

```sh
git clone {github} && cd tenda-i29-OpenWRT
python3 tools/build_like_ci.py ~/i29-build --commit {commit}
python3 tools/compare_builds.py ~/i29-build/port/bin/targets/lantiq/xrx500/openwrt-lantiq-xrx500-tenda_i29-guard-squashfs-sysupgrade.bin ../{name}/openwrt-lantiq-xrx500-tenda_i29-guard-squashfs-sysupgrade.bin
```

Without the network, from the archive alone. The images have the same bytes too:

```sh
tar xf {name}-source.tar.gz && cd {name}-source
make -C port -j$(nproc)                                 # the images are then in port/bin/targets/lantiq/xrx500
K=i29/research/kernel-6.12/antibrick
sh $K/rescue/build.sh port port/dl rescue               # rescue/rescue.img and rescue/rescue-ram.bin
sh $K/build.sh install && sh $K/install/build.sh install    # install/guard.img and install/i29-install
```

The packages that a computer needs for it: step "Install OpenWrt build dependencies" of `i29/.github/workflows/research-kernel-xrx500.yml`, and `gcc-mips-linux-gnu` for the last command.

## What has no source

`port/{firmware}/{microcode}`, the microcode of the two sockets: Intel gives none ([`LICENSES.md`](LICENSES.md)).

## What is not in the archive

Firmware of the chips of other devices, which is in none of these images:

{left}

The Wi-Fi firmware of the i29 is Tenda's: it is not here nor in the images. Each owner takes it from Tenda's own firmware file, with `i29/tools/i29_prepare_install.py`.
"""

if __name__ == "__main__":
    sys.exit(main())
