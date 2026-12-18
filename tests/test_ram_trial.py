#!/usr/bin/env python3
"""Tests for tools/ram_trial.sh on a fake router root (no root rights, no real mount).

`mount` and `umount` are replaced by stubs that log their arguments, so the tests check the
plan, the order of the mounts and of the unmounts, the services restarted, the auto-revert
timer, and above all that nothing outside the RAM directory of the fake root changes.
The script runs under BusyBox ash when it is installed (as on the router), else under sh.
"""

import hashlib
import io
import os
import pathlib
import shutil
import subprocess
import tarfile
import tempfile
import time
import unittest

REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "ram_trial.sh"
SHELL = ["busybox", "sh"] if shutil.which("busybox") else ["sh"]

STUB = """#!/bin/sh
echo "{name} $*" >> "{log}"
"""

INIT = """#!/bin/sh
echo "$(basename "$0") $1" >> "{log}"
"""

# Called through an applet link (the saved copy in the RAM directory), both fakes hand over to the
# system's tool, so the script keeps working when the saved BusyBox comes first in PATH.
FAKE_APPLET = """#!/bin/sh
name=${{0##*/}}
if [ "$name" != busybox ]; then
	echo "$0 $*" >> "{log}"
	PATH=/usr/sbin:/usr/bin:/sbin:/bin
	exec "$name" "$@"
fi
"""

# The router's BusyBox has no --list: its applets are known from the links that point to it.
STOCK_BUSYBOX = FAKE_APPLET + """echo "--list: applet not found" >&2
exit 127
"""

NEW_BUSYBOX = FAKE_APPLET + """[ "$1" = "--list" ] && printf '{applets}'
exit 0
"""

STOCK_LINKS = {"bin/ash": "busybox", "bin/sh": "busybox", "sbin/mount": "../bin/busybox"}


def make_ipk(path, files, links=None):
    """Write an OpenWrt-style .ipk: gzip tar holding data.tar.gz."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as t:
        for name, content in files.items():
            info = tarfile.TarInfo("./" + name)
            info.size = len(content)
            info.mode = 0o755
            t.addfile(info, io.BytesIO(content))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo("./" + name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            t.addfile(info)
    outer = io.BytesIO()
    with tarfile.open(fileobj=outer, mode="w:gz") as t:
        for name, content in (("debian-binary", b"2.0\n"), ("data.tar.gz", data.getvalue()),
                              ("control.tar.gz", b"")):
            info = tarfile.TarInfo("./" + name)
            info.size = len(content)
            t.addfile(info, io.BytesIO(content))
    pathlib.Path(path).write_bytes(outer.getvalue())


def tree_digest(root, skip):
    """SHA-256 over every path, link and file content under root, except under skip."""
    h = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        if pathlib.Path(dirpath) == skip or skip in pathlib.Path(dirpath).parents:
            continue
        for name in sorted(filenames + [d for d in dirnames if os.path.islink(os.path.join(dirpath, d))]):
            p = os.path.join(dirpath, name)
            h.update(p.encode())
            if os.path.islink(p):
                h.update(os.readlink(p).encode())
            elif os.path.isfile(p):
                h.update(pathlib.Path(p).read_bytes())
    return h.hexdigest()


class RamTrialTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="ramtrial-")).resolve()
        self.root = self.tmp / "root"
        self.log = self.tmp / "calls.log"
        self.svc = self.tmp / "services.log"
        self.applet_log = self.tmp / "applets.log"
        r = self.root
        for d in ("etc/config", "etc/init.d", "www/pro", "usr/libexec/rpcd", "usr/share/rpcd/acl.d",
                  "usr/share/luci/menu.d", "www/luci-static/resources/view/i29pro", "www/cgi-bin",
                  "usr/sbin", "usr/lib", "lib", "bin", "sbin", "overlay/upper", "tmp"):
            (r / d).mkdir(parents=True, exist_ok=True)
        (r / "etc/config/uhttpd").write_text("config uhttpd main # router's own\n")
        for s in ("rpcd", "uhttpd", "i29prod"):
            p = r / "etc/init.d" / s
            p.write_text(INIT.format(log=self.svc))
            p.chmod(0o755)
        (r / "www/pro/app.js").write_text("old app\n")
        (r / "usr/libexec/rpcd/i29pro").write_text("old backend\n")
        (r / "usr/sbin/i29prod").write_text("old daemon\n")
        (r / "usr/lib/libz.so.1.2.11").write_text("old zlib\n")
        os.symlink("libz.so.1.2.11", r / "usr/lib/libz.so.1")
        (r / "lib/ld-musl-mips-sf.so.1").write_text("musl\n")
        bb = r / "bin/busybox"
        bb.write_text(STOCK_BUSYBOX.format(log=self.applet_log))
        bb.chmod(0o755)
        for link, target in STOCK_LINKS.items():
            os.symlink(target, r / link)
        self.meminfo = self.tmp / "meminfo"
        self.meminfo.write_text("MemTotal: 125000 kB\nMemAvailable: 90000 kB\n")
        for name in ("mount", "umount"):
            p = self.tmp / name
            p.write_text(STUB.format(name=name, log=self.log))
            p.chmod(0o755)
        self.ram = r / "tmp/ram_trial"
        self.before = tree_digest(r, r / "tmp")

    def tearDown(self):
        subprocess.run(SHELL + [str(SCRIPT), "confirm"], env=self.env(), capture_output=True)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def env(self):
        env = dict(os.environ)
        env.update(I29_TRIAL_ROOT=str(self.root), I29_TRIAL_MOUNT=str(self.tmp / "mount"),
                   I29_TRIAL_UMOUNT=str(self.tmp / "umount"), I29_TRIAL_MEMINFO=str(self.meminfo),
                   I29_TRIAL_DIR_LIMIT_KB="4096")
        return env

    def run_trial(self, *args, ok=True, shell=None):
        p = subprocess.run((shell or SHELL) + [str(SCRIPT), *args], env=self.env(), capture_output=True,
                           text=True, timeout=120)
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def calls(self, name):
        if not self.log.exists():
            return []
        return [line.split(" ", 1)[1] for line in self.log.read_text().splitlines() if line.startswith(name + " ")]

    def busybox_artifacts(self, applets):
        art = self.tmp / "art"
        art.mkdir(exist_ok=True)
        bb = NEW_BUSYBOX.format(log=self.applet_log, applets="".join(a + "\\n" for a in applets)).encode()
        make_ipk(art / "busybox_1.37.0-1_mips_mips32.ipk", {"bin/busybox": bb})
        return art

    def assert_root_untouched(self):
        self.assertEqual(tree_digest(self.root, self.root / "tmp"), self.before,
                         "a file outside the RAM directory changed")

    # ------------------------------------------------------------------ tests
    def test_dry_run_changes_nothing(self):
        for block in ("1", "2", "3", "5"):
            out = self.run_trial("start", block).stdout
            self.assertIn("DRY RUN", out)
        self.assertEqual(self.calls("mount"), [])
        self.assertFalse(self.svc.exists())
        self.assert_root_untouched()
        self.assertFalse((self.ram / "state/blocks").exists())

    def test_backend_block_apply_status_revert(self):
        # a router running `main` already has every block-3 file, so they are bound one by one
        for rel in ("usr/libexec/i29-rdns.sh", "www/cgi-bin/metrics", "www/cgi-bin/status.json",
                    "usr/share/rpcd/acl.d/luci-app-i29-pro.json", "usr/sbin/i29-health-guard.sh",
                    "usr/sbin/i29-tune-ap-modules.sh", "usr/sbin/i29acme"):
            (self.root / rel).write_text("old\n")
        self.before = tree_digest(self.root, self.root / "tmp")
        out = self.run_trial("start", "3", "--apply").stdout
        mounts = [c.split()[-1] for c in self.calls("mount")]
        self.assertEqual(mounts[0], str(self.root / "etc"), "the /etc RAM copy must come first")
        self.assertIn(str(self.root / "usr/libexec/rpcd/i29pro"), mounts)
        self.assertIn("rpcd restart", self.svc.read_text())
        etc = self.ram / "etc"
        self.assertEqual((etc / "init.d/i29prod").read_bytes(),
                         (REPO / "luci-app-i29-pro/etc/init.d/i29prod").read_bytes())
        self.assertEqual((etc / "config/uhttpd").read_text(), "config uhttpd main # router's own\n")
        self.assertIn("Block 3 is live in RAM", out)
        self.assert_root_untouched()

        status = self.run_trial("status").stdout
        self.assertIn("3(backend)", status)
        self.assertIn("no file of", status)

        self.run_trial("start", "3", "--apply", ok=False)  # already applied: refused
        self.run_trial("revert")
        unmounts = self.calls("umount")
        self.assertEqual(unmounts, list(reversed(mounts)), "unmount must be the exact reverse")
        self.assertEqual(self.svc.read_text().splitlines()[-1], "rpcd restart")
        self.assertFalse(etc.exists())
        self.assertIn("Nothing to revert", self.run_trial("revert").stdout)
        self.assert_root_untouched()

    def test_ui_block_binds_existing_and_copies_new_files(self):
        self.run_trial("start", "2", "--apply")
        mounts = [c.split()[-1] for c in self.calls("mount")]
        # index.html is new, so the small /www/pro is copied to RAM with every new file merged in;
        # app.js lives in that copy and needs no bind of its own
        self.assertIn(str(self.root / "www/pro"), mounts)
        self.assertNotIn(str(self.root / "www/pro/app.js"), mounts)
        ram_pro = self.ram / "b2/dirs/www/pro"
        self.assertEqual((ram_pro / "app.js").read_bytes(),
                         (REPO / "luci-app-i29-pro/www/pro/app.js").read_bytes())
        self.assertTrue((ram_pro / "index.html").exists())
        self.assertFalse(self.svc.exists(), "block 2 restarts nothing")
        self.run_trial("revert")
        self.assert_root_untouched()

    def test_i29prod_needs_artifacts(self):
        p = self.run_trial("start", "4", "--apply", ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--artifacts", p.stderr)
        art = self.tmp / "art"
        art.mkdir()
        (art / "i29prod").write_text("new daemon\n")
        self.run_trial("start", "4", "--apply", "--artifacts", str(art))
        self.assertIn(str(self.root / "usr/sbin/i29prod"), [c.split()[-1] for c in self.calls("mount")])
        self.assertIn("i29prod restart", self.svc.read_text())
        self.run_trial("revert")
        self.assert_root_untouched()

    def test_mqttd_block_stages_daemon_init_and_config_in_ram(self):
        p = self.run_trial("start", "7", "--apply", ok=False)
        self.assertIn("--artifacts", p.stderr)
        art = self.tmp / "art-mq"
        art.mkdir()
        (art / "i29-mqttd").write_text("static mqtt daemon\n")
        out = self.run_trial("start", "7", "--apply", "--artifacts", str(art)).stdout
        self.assertIn("Block 3 is not applied", out)
        mounts = [c.split()[-1] for c in self.calls("mount")]
        self.assertEqual(mounts[0], str(self.root / "etc"), "the /etc RAM copy must come first")
        etc = self.ram / "etc"
        self.assertEqual((etc / "init.d/i29-mqttd").read_bytes(),
                         (REPO / "research/kernel-6.12/mqttd/files/i29-mqttd.init").read_bytes())
        cfg = (etc / "config/i29mqtt").read_text()
        self.assertIn("option enabled '0'", cfg, "the link must stay off until set up in /pro/")
        self.assertFalse(self.svc.exists(), "block 7 starts nothing by itself")
        self.assertIn("7(mqttd)", self.run_trial("status").stdout)
        self.assert_root_untouched()
        self.run_trial("revert")
        self.assertFalse(etc.exists())
        self.assert_root_untouched()

    def test_libs_block_symlinked_library_and_busybox_guard(self):
        art = self.busybox_artifacts(["ash", "sh"])  # drops "mount"
        make_ipk(art / "zlib_1.3.2-1_mips_mips32.ipk", {"usr/lib/libz.so.1.3.2": b"new zlib\n"},
                 {"usr/lib/libz.so.1": "libz.so.1.3.2"})
        p = self.run_trial("start", "6", "--apply", "--artifacts", str(art), ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("lacks these stock applets: mount", p.stdout)  # the lost applet is named
        self.assertEqual(self.calls("mount"), [])

        self.run_trial("start", "6", "--apply", "--artifacts", str(art), "--force", "--auto-revert", "0")
        mounts = self.calls("mount")
        libz = [m for m in mounts if m.endswith(str(self.root / "usr/lib/libz.so.1"))]
        self.assertEqual(len(libz), 1)
        self.assertTrue(libz[0].split()[-2].endswith("usr/lib/libz.so.1.3.2"),
                        "the symlink must be bound to the staged library file")
        # /proc/mounts shows the resolved path, so that is what must be recorded for `status`
        recorded = (self.ram / "state/mounts").read_text().splitlines()
        self.assertIn(str(self.root / "usr/lib/libz.so.1.2.11"), recorded)
        self.assertNotIn(str(self.root / "usr/lib/libz.so.1"), recorded)
        path_file = self.ram / "etc/ld-musl-mips-sf.path"
        self.assertIn("/tmp/ram_trial/lib-extra", path_file.read_text())
        self.assertTrue((self.ram / "lib-extra/libz.so.1.3.2").exists())
        self.assertTrue((self.ram / "bin/busybox").exists(), "stock BusyBox saved for the revert")
        self.run_trial("revert")
        self.assertFalse((self.ram / "bin").exists())
        self.assert_root_untouched()

    def test_busybox_with_every_stock_applet_is_accepted(self):
        art = self.busybox_artifacts(["ash", "mount", "sh", "vi"])
        out = self.run_trial("start", "6", "--apply", "--artifacts", str(art), "--auto-revert", "0").stdout
        self.assertIn("keeps every stock applet", out)
        self.assertIn(str(self.root / "bin/busybox"), [c.split()[-1] for c in self.calls("mount")])
        self.run_trial("revert")
        self.assert_root_untouched()

    def test_unknown_stock_applet_list_is_refused(self):
        # neither --list nor links: an empty list would accept any BusyBox
        for link in STOCK_LINKS:
            (self.root / link).unlink()
        art = self.busybox_artifacts(["ash", "mount", "sh"])
        p = self.run_trial("start", "6", "--apply", "--artifacts", str(art), ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("cannot list the stock BusyBox applets", p.stderr)
        self.assertEqual(self.calls("mount"), [])

    def test_busybox_timer_runs_on_the_saved_copy(self):
        # plain sh: BusyBox ash may run `sleep` as a built-in applet and never look it up in PATH
        art = self.busybox_artifacts(["ash", "mount", "sh"])
        self.run_trial("start", "6", "--apply", "--artifacts", str(art), "--auto-revert", "2", shell=["sh"])
        deadline = time.time() + 30
        while time.time() < deadline and (self.ram / "bin").exists():
            time.sleep(0.5)
        self.assertFalse((self.ram / "state/blocks").exists(), "the timer did not revert")
        self.assertIn(f"{self.ram}/bin/sleep 2", self.applet_log.read_text().splitlines())
        self.assert_root_untouched()

    def test_staged_files_are_not_counted_twice(self):
        floor = 24576
        self.meminfo.write_text(f"MemAvailable: {floor} kB\n")  # no room for the copies to come
        p = self.run_trial("start", "2", "--apply", ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("not enough RAM", p.stderr)
        # block 2 stages several hundred KiB, already missing from MemAvailable at this point
        self.meminfo.write_text(f"MemAvailable: {floor + 250} kB\n")
        self.run_trial("start", "2", "--apply")
        self.run_trial("revert")
        self.assert_root_untouched()

    def test_mips_elf_check_works_without_od(self):
        probe = subprocess.run(SHELL + ["-c", "printf a | hexdump -v -n 1 -e '1/1 \"%02x\"'"], capture_output=True)
        if probe.stdout != b"61":
            self.skipTest("no hexdump")
        src = SCRIPT.read_text()
        start = src.index("is_mips_be_elf() {")
        func = src[start:src.index("\n}\n", start) + 3]
        # the router's BusyBox has no od applet
        code = "od() { return 127; }\n" + func + 'is_mips_be_elf "$1"\n'

        def header(ei_class, data, machine):
            return b"\x7fELF" + bytes([ei_class, data, 1]) + bytes(9) + b"\x00\x02" + machine + bytes(32)

        cases = {"mips-be": (header(1, 2, b"\x00\x08"), True), "mips-le": (header(1, 1, b"\x08\x00"), False),
                 "arm-be": (header(1, 2, b"\x00\x28"), False), "script": (b"#!/bin/sh\necho not an ELF file\n", False),
                 "short": (b"\x7fELF\x01\x02", False)}
        for name, (content, want) in cases.items():
            with self.subTest(name):
                f = self.tmp / name
                f.write_bytes(content)
                rc = subprocess.run(SHELL + ["-c", code, "sh", str(f)], capture_output=True).returncode
                self.assertEqual(rc == 0, want)

    def test_webstack_block_and_auto_revert_timer(self):
        self.assertIn("auto-revert in 300 s", self.run_trial("start", "5").stdout)
        self.run_trial("start", "5", "--apply", "--auto-revert", "2")
        self.assertIn("Auto-revert in", self.run_trial("status").stdout)
        services = self.svc.read_text()
        self.assertIn("rpcd restart", services)
        self.assertIn("uhttpd restart", services)
        deadline = time.time() + 30
        while time.time() < deadline and (self.ram / "state/blocks").exists():
            time.sleep(0.5)
        self.assertFalse((self.ram / "state/blocks").exists(), "the timer did not revert")
        self.assertEqual(self.calls("umount"), list(reversed([c.split()[-1] for c in self.calls("mount")])))
        self.assert_root_untouched()

    def test_confirm_cancels_the_timer(self):
        self.run_trial("start", "2", "--apply", "--auto-revert", "2")
        self.assertIn("cancelled", self.run_trial("confirm").stdout)
        time.sleep(3.5)
        self.assertTrue((self.ram / "state/blocks").exists(), "confirm must keep the block")
        self.run_trial("revert")
        self.assert_root_untouched()


if __name__ == "__main__":
    unittest.main(verbosity=2)
