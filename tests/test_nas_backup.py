#!/usr/bin/env python3
"""NAS backup (docs/guides/NAS_BACKUP.md): router exporter + NAS puller, without a router.

The router side (luci-app-i29-pro/usr/libexec/i29-cfgexport) runs on a fake root; ssh is a stub
that runs it the way dropbear's forced command does. openssl, tar and gzip are the real ones.
"""
import fnmatch
import glob
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPORTER = os.path.join(REPO, "luci-app-i29-pro/usr/libexec/i29-cfgexport")
PULLER = os.path.join(REPO, "tools/nas/i29-nas-pull.sh")
RPCD = os.path.join(REPO, "luci-app-i29-pro/usr/libexec/rpcd/i29pro")
MODULES = os.path.join(REPO, "luci-app-i29-pro/usr/libexec/i29pro")


def read(path):
    with open(path) as f:
        return f.read()


def exporter_list():
    src = read(EXPORTER)
    block = src.split("for p in \\\n", 1)[1].split("; do", 1)[0]
    return [x.strip(" \t\\") for x in block.splitlines() if x.strip(" \t\\")]


class Lists(unittest.TestCase):
    def test_one_list_for_the_button_and_the_nas(self):
        block = read("luci-app-i29-pro/usr/libexec/i29pro/system_methods.lua").split("function M.createBackup", 1)[1].split("\nend\n", 1)[0]
        self.assertIn('"/usr/libexec/i29-cfgexport"', block)
        self.assertNotIn('"etc/', block)

    def test_every_setting_the_plugin_writes_is_saved(self):
        """A new persistent file of /pro/ must be in the backup, or be named here with the reason."""
        not_settings = {
            "/etc/i29pro_audit.log",  # a journal
            "/etc/uhttpd.crt.bak", "/etc/uhttpd.key.bak",  # the previous certificate
        }
        source = read(RPCD) + "".join(read(m) for m in sorted(glob.glob(os.path.join(MODULES, "*.lua"))))
        # Both ways of the plugin to write a path, with the first "/" or without
        files = {"/" + f for f in re.findall(r'"/?(etc/(?:i29pro_|uhttpd\.|dropbear/|crontabs/|hostapd|i29acme/|firewall\.user|rc\.local)[\w./]*)"', source)}
        self.assertIn("/etc/i29pro_qos.conf", files)
        saved = exporter_list()
        lost = [f for f in files - not_settings
                if not any(fnmatch.fnmatch(f[1:], p) or f[1:].startswith(p + "/") for p in saved)]
        self.assertEqual(lost, [])

    def test_exporter_writes_nothing_to_flash(self):
        src = read(EXPORTER)
        writes = re.findall(r">\s*(/\S+)", src)
        self.assertTrue(all(w.startswith(("/tmp/", "/dev/null")) for w in writes), writes)


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="i29nas-")
        d = self.d
        self.root = os.path.join(d, "root")
        os.makedirs(os.path.join(self.root, "etc/config"))
        os.makedirs(os.path.join(self.root, "etc/dropbear"))
        self.write("etc/config/network", "config interface 'lan'\n")
        self.write("etc/config/wireless", "option key 'SECRET-PSK-123'\n")
        self.write("etc/dropbear/authorized_keys", "ssh-ed25519 AAAA test\n")
        # the exporter, pointed at the fake root and the fake /tmp
        self.tmp = os.path.join(d, "rtmp")
        os.makedirs(self.tmp)
        src = read(EXPORTER).replace("cd / ||", 'cd "%s" ||' % self.root)
        src = src.replace("/tmp/i29_nasbackup.last", os.path.join(self.tmp, "last"))
        self.exp = os.path.join(d, "i29-cfgexport")
        self.script(self.exp, src)
        # ssh stub: dropbear forced command = the exporter, the asked command only in SSH_ORIGINAL_COMMAND
        self.mode = os.path.join(d, "ssh-mode")
        open(self.mode, "w").write("ok")
        self.ssh = os.path.join(d, "ssh")
        self.script(self.ssh, """#!/bin/sh
for a; do last=$a; done
case $(cat %s) in
  down) echo "ssh: connect to host: Connection refused" >&2; exit 255;;
  junk) echo "not an archive"; exit 0;;
  nowifi) cd %s && tar -czf - etc/config/network; exit 0;;
esac
SSH_ORIGINAL_COMMAND=$last SSH_CLIENT="10.0.0.2 5000 22" exec sh %s
""" % (self.mode, self.root, self.exp))
        self.key = os.path.join(d, "mac-key.pem")
        self.cert = os.path.join(d, "cert.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", self.key,
                        "-out", self.cert, "-days", "30", "-subj", "/CN=i29 backup test"],
                       check=True, capture_output=True)
        open(os.path.join(d, "id"), "w").write("fake key\n")
        open(os.path.join(d, "kh"), "w").write("[router]:22 ssh-ed25519 AAAA\n")
        self.dest = os.path.join(d, "dest")
        self.conf = os.path.join(d, "conf")
        self.set_conf(KEEP=3)

    def tearDown(self):
        shutil.rmtree(self.d)

    def write(self, rel, text):
        with open(os.path.join(self.root, rel), "w") as f:
            f.write(text)

    def script(self, path, text):
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def set_conf(self, **kw):
        c = dict(ROUTER="router", PORT="22", SSH_KEY=os.path.join(self.d, "id"),
                 KNOWN_HOSTS=os.path.join(self.d, "kh"), CERT=self.cert, DEST=self.dest, SSH=self.ssh)
        c.update({k: str(v) for k, v in kw.items()})
        with open(self.conf, "w") as f:
            f.write("".join("%s=%s\n" % kv for kv in c.items()))

    def pull(self, *args):
        return subprocess.run(["sh", PULLER, "-c", self.conf] + list(args), capture_output=True, text=True)

    def copies(self):
        if not os.path.isdir(self.dest):
            return []
        return sorted(f for f in os.listdir(self.dest) if f.endswith(".p7m"))

    def decrypt(self, name):
        p = subprocess.run(["sh", PULLER, "decrypt", os.path.join(self.dest, name), self.key],
                           capture_output=True, check=True)
        return subprocess.run(["tar", "-xzO", "etc/config/wireless"], input=p.stdout,
                              capture_output=True, check=True).stdout.decode()

    def test_check_mode(self):
        r = self.pull("check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("i29-cfgexport 1 ok", r.stdout)
        self.assertEqual(self.copies(), [])

    def test_save_encrypted_dedupe_and_rotate(self):
        r = self.pull()
        self.assertEqual(r.returncode, 0, r.stderr)
        first = self.copies()
        self.assertEqual(len(first), 1)
        with open(os.path.join(self.dest, first[0]), "rb") as f:
            raw = f.read()
        self.assertNotIn(b"SECRET-PSK-123", raw)
        self.assertIn("SECRET-PSK-123", self.decrypt(first[0]))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "last")), "router did not record the export")
        mode = stat.S_IMODE(os.stat(os.path.join(self.dest, first[0])).st_mode)
        self.assertEqual(mode & 0o077, 0, oct(mode))
        # unchanged: nothing new
        r = self.pull()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("unchanged", r.stdout)
        self.assertEqual(self.copies(), first)
        # four changes, KEEP=3: the three newest stay
        for i in range(4):
            self.write("etc/config/wireless", "option key 'PSK-%d'\n" % i)
            os.utime(os.path.join(self.root, "etc/config/wireless"), (1000 + i, 1000 + i))
            subprocess.run(["sleep", "1.1"])
            r = self.pull()
            self.assertEqual(r.returncode, 0, r.stderr)
        names = self.copies()
        self.assertEqual(len(names), 3)
        self.assertIn("PSK-3", self.decrypt(names[-1]))
        self.assertIn("PSK-1", self.decrypt(names[0]))
        self.assertFalse([f for f in os.listdir(self.dest) if f.endswith(".part")])

    def test_refusals_keep_nothing(self):
        for mode, code in (("down", 2), ("junk", 3), ("nowifi", 3)):
            open(self.mode, "w").write(mode)
            r = self.pull()
            self.assertEqual(r.returncode, code, (mode, r.stdout, r.stderr))
            self.assertEqual(self.copies(), [], mode)
            self.assertFalse(os.path.exists(os.path.join(self.dest, ".i29-nas-pull.lock")), mode)

    def test_config_errors(self):
        os.remove(os.path.join(self.d, "kh"))
        open(os.path.join(self.d, "kh"), "w").close()
        r = self.pull()
        self.assertEqual(r.returncode, 1)
        self.assertIn("known_hosts", r.stderr)
        self.set_conf(CERT=os.path.join(self.d, "id"))
        open(os.path.join(self.d, "kh"), "w").write("x\n")
        r = self.pull()
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a certificate", r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
