#!/usr/bin/env python3
"""End-to-end synthetic CI test for tools/build_pro_firmware.py and tools/verify_core.py."""

import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))

import build_pro_firmware as bpf  # noqa: E402
import minify_pro  # noqa: E402


def make_synthetic_uimage_kernel():
    """Return exactly 2 MiB (0x200000 B) containing a valid uImage header + padded payload."""
    payload = b"SYNTHETIC_KERNEL_" + os.urandom(4096)
    dcrc = zlib.crc32(payload) & 0xFFFFFFFF
    hdr = bytearray(64)
    struct.pack_into(">IIIIIII", hdr, 0, bpf.UIMAGE_MAGIC, 0, 1700000000, len(payload), 0x80002000, 0x80002000, dcrc)
    hdr[0x1C:0x20] = bytes([5, 14, 2, 3])  # Linux / MIPS / Kernel / LZMA
    name = b"Linux-4.9.206-synth"
    hdr[0x20:0x20 + len(name)] = name
    hz = bytearray(hdr)
    hz[4:8] = b"\0\0\0\0"
    struct.pack_into(">I", hdr, 4, zlib.crc32(bytes(hz)) & 0xFFFFFFFF)
    blob = bytes(hdr) + payload
    return blob + b"\xff" * ((bpf.KERN_END - bpf.HDR) - len(blob))


def make_synthetic_elf(td):
    elf = bytearray(52)
    elf[:4] = b"\x7fELF"
    elf[4] = 1
    elf[5] = 2
    elf[6] = 1
    struct.pack_into(">H", elf, 16, 2)
    struct.pack_into(">H", elf, 18, 8)
    struct.pack_into(">I", elf, 36, 0x50001005)
    path = os.path.join(td, "synthetic-i29prod")
    open(path, "wb").write(bytes(elf))
    os.chmod(path, 0o755)
    return path


def make_synthetic_input_bin(td):
    orig_root = os.path.join(td, "orig_rootfs")
    os.makedirs(orig_root, exist_ok=True)

    for rel in bpf.REQUIRED_INVARIANTS:
        p = os.path.join(orig_root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(b"placeholder:" + rel.encode())

    open(os.path.join(orig_root, "etc/passwd"), "w").write(
        "root:x:0:0:root:/root:/bin/ash\n"
        "dnsmasq:x:453:453:dnsmasq:/var/run/dnsmasq:/bin/false\n"
    )
    open(os.path.join(orig_root, "etc/shadow"), "w").write("root::18000:0:99999:7:::\n")
    open(os.path.join(orig_root, "etc/rc.local"), "w").write("#!/bin/sh\nexit 0\n")
    os.makedirs(os.path.join(orig_root, "etc/crontabs"), exist_ok=True)
    open(os.path.join(orig_root, "etc/crontabs/root"), "w").write(
        "*/5 * * * * /etc/sh/iw_scan.sh\n0 3 * * * /etc/sh/schedulereboot\n"
    )
    mac80211 = os.path.join(orig_root, "lib/netifd/wireless/mac80211.sh")
    os.makedirs(os.path.dirname(mac80211), exist_ok=True)
    open(mac80211, "w").write(
        "#!/bin/sh\n"
        "\t\t\t\tiw dev wlan0 iwlwav sBfMode 4\n"
        "\t\t\t\t# td acs schedule start\n"
        "\t\t\t\techo '* * * * * /etc/sh/iw_scan.sh' >> /etc/crontabs/root\n"
        "\t\t\t\t# td acs schedule stop\n"
    )
    os.makedirs(os.path.join(orig_root, "etc/config"), exist_ok=True)
    open(os.path.join(orig_root, "etc/config/rpcd"), "w").write(
        "config rpcd\n\toption socket /var/run/ubus.sock\n\toption timeout 30\n"
    )
    os.makedirs(os.path.join(orig_root, "etc/sh"), exist_ok=True)
    open(os.path.join(orig_root, "etc/sh/iw_scan.sh"), "w").write("#!/bin/sh\niw dev wlan0 scan\n")

    # Factory bloat paths expected to be purged
    for bloat in ("usr/sbin/httpd", "www/web/index.html", "bin/ucloud", "bin/ate"):
        bp = os.path.join(orig_root, bloat)
        os.makedirs(os.path.dirname(bp), exist_ok=True)
        open(bp, "wb").write(b"bloat" * 64)

    os.makedirs(os.path.join(orig_root, "etc/rc.d"), exist_ok=True)
    sq_in = os.path.join(td, "orig.sqsh")
    subprocess.run(["mksquashfs", orig_root, sq_in, "-comp", "xz", "-b", "262144", "-noappend"], check=True)

    payload = make_synthetic_uimage_kernel() + open(sq_in, "rb").read()
    hdr = bytearray(bpf.HDR)
    struct.pack_into(">I", hdr, 0x00, bpf.UIMAGE_MAGIC)
    struct.pack_into(">I", hdr, 0x0C, len(payload))
    struct.pack_into(">I", hdr, 0x18, bpf.tenda_crc(payload))
    hdr[0x20:0x28] = bpf.ORDER_PATTERN
    struct.pack_into(">I", hdr, 0x28, bpf.HDR + len(payload))
    struct.pack_into(">I", hdr, 0x04, bpf.tenda_hcrc(hdr))

    in_bin = os.path.join(td, "synthetic_orig.bin")
    open(in_bin, "wb").write(bytes(hdr) + payload)
    return in_bin


def test_minify_python_fallback():
    with tempfile.TemporaryDirectory(prefix="i29_minify_fallback_") as td:
        src = os.path.join(td, "src")
        dst = os.path.join(td, "dst")
        os.makedirs(src)
        html = b"<pre>first  line\n    second</pre><textarea> a   b </textarea>\n"
        js = b"const value = `first\n  // keep this template line\nlast`;\n"
        css = b".a { color: red; }\n"
        open(os.path.join(src, "index.html"), "wb").write(html)
        open(os.path.join(src, "app.js"), "wb").write(js)
        open(os.path.join(src, "app.css"), "wb").write(css)
        log = StringIO()
        with mock.patch.object(minify_pro.shutil, "which", return_value=None):
            with redirect_stdout(log):
                minify_pro.minify_dir(src, dst, use_esbuild=False)

        assert open(os.path.join(dst, "index.html"), "rb").read() == html
        assert open(os.path.join(dst, "app.js"), "rb").read() == js
        assert open(os.path.join(dst, "app.css"), "rb").read() == b".a{color:red}\n"
        assert "Fallback used:" in log.getvalue()
        assert "HTML (copied unchanged)" in log.getvalue()
        assert "JS (copied unchanged)" in log.getvalue()


def test_firmware_builder_guards():
    with tempfile.TemporaryDirectory(prefix="i29_builder_guards_") as td:
        packages = os.path.join(td, "packages")
        pro_dir = os.path.join(td, "luci-app-i29-pro", "www", "pro")
        os.makedirs(packages)
        os.makedirs(pro_dir)
        open(os.path.join(packages, "fixture.ipk"), "wb").write(b"fixture")
        open(os.path.join(pro_dir, "app.js"), "wb").write(b"app")
        open(os.path.join(pro_dir, "app.js.map"), "wb").write(b"map")
        open(os.path.join(pro_dir, "._AppleDouble"), "wb").write(b"metadata")

        ipks, i29_files, _ = bpf.collect_repo_payload(td)
        assert len(ipks) == 1
        assert [os.path.basename(p) for p in i29_files] == ["app.js"]

        try:
            bpf.build("missing-input.bin", "unused-output.bin", td,
                      "TestFirmwarePw123!", without_i29prod=False)
        except SystemExit as exc:
            assert "no i29prod binary found" in str(exc)
        else:
            raise AssertionError("builder must fail when i29prod is missing")
        assert bpf.resolve_i29prod_binary(td, without_i29prod=True) is None


def _make_ipk(path, members):
    """members: (name, "file"|"sym", payload bytes | link target)"""
    import io
    import tarfile
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as t:
        for name, kind, extra in members:
            ti = tarfile.TarInfo(name)
            if kind == "sym":
                ti.type, ti.linkname = tarfile.SYMTYPE, extra
                t.addfile(ti)
            else:
                ti.size = len(extra)
                t.addfile(ti, io.BytesIO(extra))
    outer = io.BytesIO()
    with tarfile.open(fileobj=outer, mode="w:gz") as t:
        raw = data.getvalue()
        ti = tarfile.TarInfo("./data.tar.gz")
        ti.size = len(raw)
        t.addfile(ti, io.BytesIO(raw))
    open(path, "wb").write(outer.getvalue())


def test_ipk_extraction_stays_in_rootfs():
    """A crafted .ipk must never write outside the staged rootfs through a symlink."""
    with tempfile.TemporaryDirectory(prefix="i29_ipk_") as td:
        root = os.path.join(td, "rootfs")
        os.makedirs(root)
        ipk = os.path.join(td, "t.ipk")
        evil = [
            [("./a", "sym", "/"), ("./a/../../PWNED", "file", b"x")],
            [("./b", "sym", "../.."), ("./b/PWNED", "file", b"x")],
            [("./c", "sym", td), ("./c/PWNED", "file", b"x")],
            [("./d", "sym", "/"), ("./d/etc/PWNED", "file", b"x")],  # would hit the build host's /etc
        ]
        for members in evil:
            _make_ipk(ipk, members)
            try:
                bpf.extract_ipk_data(ipk, root)
            except SystemExit:
                pass
            else:
                raise AssertionError(f"crafted ipk accepted: {members}")
            assert not os.path.exists(os.path.join(td, "PWNED"))
        _make_ipk(ipk, [("./usr/bin/real", "file", b"bin"), ("./usr/bin/link", "sym", "real"),
                        ("./usr/sbin/abs", "sym", "/usr/bin/real"), ("./usr/sbin/rel", "sym", "../bin/real")])
        bpf.extract_ipk_data(ipk, root)
        assert open(os.path.join(root, "usr/sbin/rel"), "rb").read() == b"bin"
        assert os.readlink(os.path.join(root, "usr/sbin/abs")) == "/usr/bin/real"


def main():
    # rc.local hook injection: only the final top-level `exit 0` is replaced
    rc_in = "#!/bin/sh\nif [ -f /x ]; then\n\texit 0\nfi\nexit 0 \n"
    rc_out = bpf.inject_rc_local_hook(rc_in, "HOOK\nexit 0")
    assert rc_out == "#!/bin/sh\nif [ -f /x ]; then\n\texit 0\nfi\nHOOK\nexit 0\n", repr(rc_out)
    assert bpf.inject_rc_local_hook("#!/bin/sh\n", "HOOK\nexit 0").endswith("HOOK\nexit 0\n")

    test_minify_python_fallback()
    test_firmware_builder_guards()
    test_ipk_extraction_stays_in_rootfs()

    for tool in ("unsquashfs", "mksquashfs"):
        if not shutil.which(tool):
            sys.exit(f"ERR: {tool} required in PATH")

    with tempfile.TemporaryDirectory(prefix="i29_fw_selftest_") as td:
        in_bin = make_synthetic_input_bin(td)
        out_bin = os.path.join(td, "synthetic_pro.bin")
        i29prod_stub = make_synthetic_elf(td)

        bpf.build(in_bin, out_bin, REPO_ROOT, "TestFirmwarePw123!", keep_telnet=False,
                  i29prod_bin=i29prod_stub, without_i29prod=False)

        # Verify output container, CRCs, kernel identity, and SquashFS header
        subprocess.run([sys.executable, os.path.join(REPO_ROOT, "tools/verify_core.py"), out_bin], check=True)
        raw_in = open(in_bin, "rb").read()
        raw_out = open(out_bin, "rb").read()
        bpf.verify_input_firmware(raw_out)
        assert raw_in[bpf.HDR:bpf.KERN_END] == raw_out[bpf.HDR:bpf.KERN_END], "Kernel section was altered!"

        # Unsquash produced firmware and inspect rootfs contents
        sq_out = os.path.join(td, "out.sqsh")
        ex_dir = os.path.join(td, "out_rootfs")
        open(sq_out, "wb").write(raw_out[bpf.KERN_END:])
        subprocess.run(["unsquashfs", "-no-xattrs", "-d", ex_dir, sq_out], check=True)

        i29prod = os.path.join(ex_dir, "usr/sbin/i29prod")
        assert os.path.isfile(i29prod) and os.stat(i29prod).st_mode & 0o111
        assert os.readlink(os.path.join(ex_dir, "etc/rc.d/S60i29prod")) == "../init.d/i29prod"

        for purged in ("usr/sbin/httpd", "www/web", "bin/ucloud", "bin/ate"):
            assert not os.path.lexists(os.path.join(ex_dir, purged)), f"Bloat survived purge: {purged}"

        for must_exist in (
            "lib/modules/4.9.206/mtlk.ko",
            "usr/sbin/dropbear",
            "usr/sbin/i29acme",
            "lib/libustream-ssl.so",
            "usr/libexec/rpcd/i29pro",
            "www/cgi-bin/metrics",
            "www/cgi-bin/status.json",
            "www/pro/index.html",
            "www/pro/app.js",
            "www/pro/i18n.js",
            "www/pro/sw.js",
            "usr/sbin/i29-health-guard.sh",
            "etc/hotplug.d/net/99-i29-rps",
            "etc/i29pro_txlimit",
            "etc/i29pro_cpu.profile",
            "etc/rc.d/S12rpcd",
            "etc/rc.d/S19dropbear",
            "etc/rc.d/S50uhttpd",
        ):
            assert os.path.lexists(os.path.join(ex_dir, must_exist)), f"Missing in built rootfs: {must_exist}"

        for must_exist in (
            "etc/rc.d/S09i29-rollback",
            "etc/sysctl.d/99-i29-pro.conf",
            "etc/firewall.user",
            "etc/uci-defaults/99-i29-pro-init",
            "etc/config/luci",
            "usr/sbin/dnsmasq",
            "usr/bin/iperf3",
            "www/pro/sw.js",
        ):
            assert os.path.lexists(os.path.join(ex_dir, must_exist)), f"Missing expanded synthetic check: {must_exist}"
        sw = open(os.path.join(ex_dir, "www/pro/sw.js")).read()
        assert "i29pro-v" in sw

        uh = open(os.path.join(ex_dir, "etc/config/uhttpd")).read()
        assert "\toption ubus_prefix\t/ubus" in uh, "uhttpd missing ubus_prefix /ubus"
        assert "\toption ubus_socket\t/var/run/ubus/ubus.sock" in uh, "uhttpd missing ubus_socket"
        assert "\toption key_type\tec" in uh, "uhttpd missing ECDSA P-256 key_type"

        rc = open(os.path.join(ex_dir, "etc/rc.local")).read()
        assert "/usr/sbin/i29-health-guard.sh --hw-only" in rc, "rc.local missing --hw-only hook"

        hp = open(os.path.join(ex_dir, "etc/hotplug.d/net/99-i29-rps")).read()
        assert "wlan0|wlan2" in hp and "--hw-only" in hp, "hotplug missing wlan0|wlan2 --hw-only hook"

        tx = open(os.path.join(ex_dir, "etc/i29pro_txlimit")).read()
        assert "tx24=20" in tx and "tx5=23" in tx, "Unexpected default TX limit"
        assert open(os.path.join(ex_dir, "etc/i29pro_cpu.profile")).read().strip() == "balanced"

        # First boot (spec T2/T3): reconciliation script, HTTPS lockout guard, landing page
        for exe in ("etc/uci-defaults/99-i29-pro-init", "etc/init.d/i29-https-guard"):
            p = os.path.join(ex_dir, exe)
            assert os.path.isfile(p) and os.stat(p).st_mode & 0o111, f"{exe} missing or not executable"
        assert os.readlink(os.path.join(ex_dir, "etc/rc.d/S96i29-https-guard")) == "../init.d/i29-https-guard"
        landing = open(os.path.join(ex_dir, "www/index.html")).read()
        assert 'URL=pro/' in landing and "<script" not in landing, "landing page must redirect to /pro/ without scripts"

        fw = open(os.path.join(ex_dir, "etc/firewall.user")).read()
        assert "! -i br-lan" in fw and "i29_ssh_lan_only" in fw, "SSH LAN-only rule missing"
        assert "i29_web_lan_only" in fw, "Web LAN-only rule missing"
        assert fw.index("i29_ssh_lan_only") < fw.index("i29_ssh_rl"), "LAN-only rule must precede SSH rate limit"
        # seen on the i29 on 2026-12-17: br-lan does not exist yet when the firewall runs at boot
        assert "uci -q get network.lan.type" in fw, "LAN-only rules would be missing after a boot"

        # Root hash: MD5-crypt ($1$, musl-compatible) with a random salt that verifies.
        root_hash = next(l for l in open(os.path.join(ex_dir, "etc/shadow")).read().splitlines()
                         if l.startswith("root:")).split(":")[1]
        assert root_hash.startswith("$1$"), f"Unexpected root hash format: {root_hash[:4]}"
        salt = root_hash.split("$")[2]
        assert salt != hashlib.sha256(b"TestFirmwarePw123!").hexdigest()[:8], "Salt derived from password"
        recheck = subprocess.run(["openssl", "passwd", "-1", "-salt", salt, "-stdin"],
                                 input="TestFirmwarePw123!\n", capture_output=True, text=True, check=True)
        assert recheck.stdout.strip() == root_hash, "Root hash does not verify against the build password"
        salts = {bpf.md5_crypt_pw("TestFirmwarePw123!").split("$")[2] for _ in range(8)}
        assert len(salts) == 8, "MD5-crypt salt is not random"

        # Same input and fixed credentials must produce identical bytes.
        out_bin_2 = os.path.join(td, "synthetic_pro_2.bin")
        with mock.patch.object(bpf, "md5_crypt_pw",
                               return_value="$1$fixedsalt$abcdefghijklmnopqrstuvwx"):
            bpf.build(in_bin, out_bin_2, REPO_ROOT, "TestFirmwarePw123!",
                      keep_telnet=False, i29prod_bin=i29prod_stub, without_i29prod=False)
        with mock.patch.object(bpf, "md5_crypt_pw",
                               return_value="$1$fixedsalt$abcdefghijklmnopqrstuvwx"):
            out_bin_3 = os.path.join(td, "synthetic_pro_3.bin")
            bpf.build(in_bin, out_bin_3, REPO_ROOT, "TestFirmwarePw123!",
                      keep_telnet=False, i29prod_bin=i29prod_stub, without_i29prod=False)
        assert open(out_bin_2, "rb").read() == open(out_bin_3, "rb").read(), \
            "Two identical firmware builds are not reproducible"

        print(f"PASS: synthetic firmware build self-test OK (sha256={hashlib.sha256(raw_out).hexdigest()[:16]}...)")


if __name__ == "__main__":
    main()
