#!/usr/bin/env python3
"""Minimal QEMU driver for an OpenWrt 19.07.1 malta big-endian "virtual router".

Boots the official initramfs kernel under qemu-system-mips (MIPS32 BE, musl 1.1.24, procd,
netifd, br-lan, mac80211_hwsim radios) and drives its serial console. Used by
tests/vm/router_vm_test.py to run the i29 Pro Path A stack (our mips_mips32 packages, i29prod,
rpcd plugin, deploy/harden/verify scripts) on a real OpenWrt userland without i29 hardware.

Not emulated: the i29 kernel 4.9.206 (malta runs 4.14), the interAptiv CPU, WAV600 mtlk Wi-Fi,
Intel PPA offload, GSWIP switch, thermal sensors and the vendor /rom libraries.
"""
import hashlib
import os
import re
import socket
import subprocess
import time
import urllib.request

BASE = "https://downloads.openwrt.org/releases/19.07.1/targets/malta/be/"
KERNEL = "openwrt-19.07.1-malta-be-vmlinux-initramfs.elf"
KERNEL_SHA256 = "6f0b6e2a3fe5dd64cea91cecdc00aae84f2f781925f1e48cfc7d8778d692f0ff"
PROMPT = re.compile(rb"root@[^:]+:[^#]*# ")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PROMPT_LINE = re.compile(r"^root@[^#]*# ")


def fetch_kernel(cache_dir):
    path = os.path.join(cache_dir, KERNEL)
    if not os.path.isfile(path):
        os.makedirs(cache_dir, exist_ok=True)
        urllib.request.urlretrieve(BASE + KERNEL, path + ".part")
        os.replace(path + ".part", path)
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    if digest != KERNEL_SHA256:
        raise SystemExit(f"kernel SHA-256 mismatch: {digest}")
    return path


class RouterVM:
    """OpenWrt malta-be VM. Guest LAN 192.168.1.0/24, router 192.168.1.1, host 192.168.1.2."""

    def __init__(self, kernel, serial_port=4555, mem_mb=256, hostfwd=None, log_path=None, append="console=ttyS0", extra_args=()):
        self.kernel = kernel
        self.serial_port = serial_port
        self.mem_mb = mem_mb
        self.hostfwd = hostfwd or {}
        self.append, self.extra_args = append, list(extra_args)
        self.proc = None
        self.sock = None
        self.buf = b""
        self.seq = 0
        self.log = open(log_path, "ab") if log_path else None

    # ------------------------------------------------------------------ lifecycle
    def start(self, boot_timeout=300, configure=True):
        fwd = "".join(f",hostfwd=tcp::{h}-192.168.1.1:{g}" for h, g in self.hostfwd.items())
        cmd = [
            "qemu-system-mips", "-M", "malta", "-m", str(self.mem_mb), "-nographic", "-vga", "none",
            "-kernel", self.kernel,
            "-append", self.append, *self.extra_args,
            "-serial", f"tcp:127.0.0.1:{self.serial_port},server,nowait",
            "-monitor", "none",
            "-netdev", f"user,id=lan,net=192.168.1.0/24,host=192.168.1.2,dhcpstart=192.168.1.100{fwd}",
            "-device", "pcnet,netdev=lan,romfile=",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(100):
            if self.proc.poll() is not None:
                raise RuntimeError("qemu exited: " + self.proc.stderr.read().decode(errors="replace"))
            try:
                self.sock = socket.create_connection(("127.0.0.1", self.serial_port), timeout=2)
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("cannot connect to the QEMU serial port")
        self.sock.settimeout(1.0)
        self._wait_for(re.compile(rb"Please press Enter to activate this console"), boot_timeout)
        time.sleep(2)
        self._send(b"\n")
        self._wait_for(PROMPT, 30)
        self.run("dmesg -n 1; stty -echo 2>/dev/null; export TERM=dumb; true")
        self._wait_until("logread | grep -q 'init complete'", boot_timeout, "procd init")
        if configure:
            self.configure_ap_mode()
        self._wait_until("ifconfig br-lan 2>/dev/null | grep -q 'inet addr:192.168.1.1' "
                         "&& pidof rpcd >/dev/null && pidof uhttpd >/dev/null", 120, "br-lan + rpcd + uhttpd")

    def _wait_until(self, check, timeout, what):
        deadline = time.time() + timeout
        while time.time() < deadline:
            rc, _ = self.run(check, timeout=30)
            if rc == 0:
                return
            time.sleep(3)
        raise TimeoutError(f"router not ready: {what}")

    def configure_ap_mode(self):
        """Mirror the i29 AP-bridge layout: br-lan on the single NIC, static 192.168.1.1, uplink
        through the QEMU host (192.168.1.2, DNS 192.168.1.3). malta's default makes eth0 a WAN."""
        rc, out = self.run(
            "uci -q delete network.wan; uci -q delete network.wan6; "
            "uci set network.lan=interface; uci set network.lan.type=bridge; "
            "uci set network.lan.ifname=eth0; uci set network.lan.proto=static; "
            "uci set network.lan.ipaddr=192.168.1.1; uci set network.lan.netmask=255.255.255.0; "
            "uci set network.lan.gateway=192.168.1.2; uci set network.lan.dns=192.168.1.3; "
            "uci commit network; /etc/init.d/network restart", timeout=120)
        if rc != 0:
            raise RuntimeError("network setup failed: " + out)

    def stop(self):
        try:
            if self.sock:
                self.sock.close()
        finally:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()

    # ------------------------------------------------------------------ console I/O
    def _send(self, data):
        self.sock.sendall(data)

    def _read(self):
        try:
            chunk = self.sock.recv(65536)
        except socket.timeout:
            return b""
        if self.log and chunk:
            self.log.write(chunk)
            self.log.flush()
        return chunk

    def _wait_for(self, pattern, timeout):
        """Wait until `pattern` appears in the console stream; return (text_before, match)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            m = pattern.search(self.buf)
            if m:
                out = self.buf[:m.start()]
                self.buf = self.buf[m.end():]
                return out, m
            self.buf += self._read()
        raise TimeoutError(f"timeout waiting for {pattern.pattern!r}; last output: {self.buf[-600:]!r}")

    def run(self, command, timeout=120):
        """Run a shell command on the router; returns (exit_code, combined stdout+stderr)."""
        self.seq += 1
        n = str(self.seq)
        self.buf = b""
        # Begin/end markers are assembled by printf from split arguments, so the echoed
        # command line itself can never match them.
        line = ("printf '%s%s\\n' '__I29B' '" + n + "__'; { " + command + "\n} 2>&1; "
                "printf '%s%s%s%s\\n' '__I29E' '" + n + "_' \"$?\" '__'\n")
        self._send(line.encode())
        self._wait_for(re.compile(rb"__I29B" + n.encode() + rb"__\r?\n"), timeout)
        out, m = self._wait_for(re.compile(rb"__I29E" + n.encode() + rb"_(\d+)__"), timeout)
        text = ANSI.sub("", out.decode("utf-8", "replace").replace("\r", ""))
        lines = [l for l in text.split("\n") if not PROMPT_LINE.match(l)]
        return int(m.group(1)), "\n".join(lines).strip()
