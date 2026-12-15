#!/usr/bin/env python3
"""Unit tests for tools/ubus_stack.py: the ELF dynamic-section reader and the web stack gates,
on synthetic ELF32 big-endian MIPS files."""

import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))

import ubus_stack as us  # noqa: E402

NEW_UBOX = f"libubox.so.{us.UBOX}"
NEW_UBUS = f"libubus.so.{us.UBUS}"


def make_elf(soname=None, needed=(), exports=(), mips16=False, extra=b""):
    """Minimal ELF32 BE MIPS shared object: one PT_LOAD over the whole file at vaddr 0 and a
    PT_DYNAMIC with DT_NEEDED/DT_SONAME/DT_STRTAB/DT_SYMTAB/DT_MIPS_SYMTABNO."""
    strtab = b"\0"
    offs = {}
    for s in [soname or ""] + list(needed) + list(exports):
        if s and s not in offs:
            offs[s] = len(strtab)
            strtab += s.encode() + b"\0"
    hdr, ph = 52, 32 * 2
    str_off = hdr + ph
    sym_off = str_off + len(strtab) + (-len(strtab) % 4)
    syms = b"\0" * 16 + b"".join(struct.pack(">IIIBBH", offs[e], 0x1000, 4, 0x12, 0, 1) for e in exports)
    dyn_off = sym_off + len(syms)
    dyn = [(1, offs[n]) for n in needed]
    if soname:
        dyn.append((14, offs[soname]))
    dyn += [(5, str_off), (6, sym_off), (0x70000011, 1 + len(exports)), (0, 0)]
    dynb = b"".join(struct.pack(">iI", t, v) for t, v in dyn)
    size = dyn_off + len(dynb) + len(extra)
    flags = 0x70001005 | (0x04000000 if mips16 else 0)
    ehdr = b"\x7fELF\x01\x02\x01" + b"\0" * 9 + struct.pack(">HHIIIIIHHHHHH", 3, 8, 1, 0, hdr, 0, flags,
                                                            hdr, 32, 2, 40, 0, 0)
    phdrs = struct.pack(">8I", 1, 0, 0, 0, size, size, 5, 0x1000) + \
        struct.pack(">8I", 2, dyn_off, dyn_off, dyn_off, len(dynb), len(dynb), 6, 4)
    body = ehdr + phdrs + strtab + b"\0" * (-len(strtab) % 4) + syms + dynb + extra
    assert len(body) == size
    return body


def ustream(exports=("ustream_ssl_ops",), needed=(NEW_UBOX, "libc.so"), tls13=True):
    return make_elf("libustream-ssl.so", needed, exports, extra=b"TLS1-3-AES-128-GCM-SHA256\0" if tls13 else b"")


def base_set():
    """A consistent little set: new libubox, libubus, uhttpd, rpcd, libustream-ssl."""
    return {
        f"libubox{us.UBOX}": ({f"lib/{NEW_UBOX}": make_elf(NEW_UBOX, ["libc.so"], ["uloop_run"])}, {}),
        f"libubus{us.UBUS}": ({f"lib/{NEW_UBUS}": make_elf(NEW_UBUS, [NEW_UBOX, "libc.so"], ["ubus_connect"])}, {}),
        "uhttpd": ({"usr/sbin/uhttpd": make_elf(None, [NEW_UBOX, "libc.so"])}, {}),
        "rpcd": ({"sbin/rpcd": make_elf(None, [NEW_UBUS, NEW_UBOX, "libc.so"])}, {}),
        "libustream-mbedtls20201210": ({"lib/libustream-ssl.so": ustream()}, {}),
    }


def kinds(errors):
    return sorted({e.split("]")[0] + "]" for e in errors})


class TestElfDynamic(unittest.TestCase):
    def test_reads_soname_needed_exports(self):
        info = us.elf_dynamic(make_elf("libfoo.so.1", ["libc.so", "libbar.so.2"], ["foo_a", "foo_b"]))
        self.assertEqual(info["soname"], "libfoo.so.1")
        self.assertEqual(info["needed"], ["libc.so", "libbar.so.2"])
        self.assertEqual(info["exports"], ["foo_a", "foo_b"])

    def test_rejects_non_elf(self):
        with self.assertRaises(ValueError):
            us.elf_dynamic(b"#!/bin/sh\n")


class TestGates(unittest.TestCase):
    def test_consistent_set_passes(self):
        self.assertEqual(us.check_set(base_set(), others={}, replaced_files={}), [])

    def test_legacy_needed_is_refused(self):
        s = base_set()
        s["uhttpd"] = ({"usr/sbin/uhttpd": make_elf(None, ["libubox.so", "libc.so"])}, {})
        self.assertIn("[needed]", kinds(us.check_set(s)))

    def test_mips16_is_refused(self):
        s = base_set()
        s["rpcd"] = ({"sbin/rpcd": make_elf(None, [NEW_UBOX], mips16=True)}, {})
        self.assertIn("[elf]", kinds(us.check_set(s)))

    def test_unversioned_family_soname_is_refused(self):
        s = base_set()
        s[f"libubox{us.UBOX}"] = ({"lib/libubox.so": make_elf("libubox.so", ["libc.so"])}, {})
        k = kinds(us.check_set(s))
        self.assertIn("[shadow]", k)
        self.assertIn("[soname]", k)

    def test_uclient_fetch_may_shadow(self):
        s = base_set()
        s["uclient-fetch"] = ({"bin/uclient-fetch": make_elf(None, [NEW_UBOX])}, {})
        self.assertEqual(us.check_set(s), [])

    def test_ustream_leaking_mbedtls_is_refused(self):
        s = base_set()
        s["libustream-mbedtls20201210"] = ({"lib/libustream-ssl.so": ustream(("ustream_ssl_ops", "mbedtls_ssl_read"))}, {})
        self.assertIn("[ustream]", kinds(us.check_set(s)))

    def test_ustream_without_tls13_or_with_shared_mbedtls_is_refused(self):
        for lib in (ustream(tls13=False), ustream(needed=(NEW_UBOX, "libmbedtls.so.21"))):
            s = base_set()
            s["libustream-mbedtls20201210"] = ({"lib/libustream-ssl.so": lib}, {})
            self.assertIn("[ustream]", kinds(us.check_set(s)))

    def test_parity_and_rename(self):
        replaced = {"usr/lib/rpcd/file.so": "rpcd-mod-file", "usr/share/libiwinfo/hardware.txt": "libiwinfo20181126"}
        errors = us.check_set(base_set(), replaced_files=replaced)
        self.assertEqual(len(errors), 2)  # neither file.so nor devices.txt (the rename target) is in the set
        s = base_set()
        s["x"] = ({"usr/lib/rpcd/file.so": make_elf(None, [NEW_UBOX]), "usr/share/libiwinfo/devices.txt": b"x"}, {})
        self.assertEqual(us.check_set(s, replaced_files=replaced), [])

    def test_process_mixing_two_families_is_refused(self):
        # an old Pro plugin still linked to the stock libubox.so, loaded by the new rpcd
        others = {"old-plugin": ({"usr/lib/rpcd/old.so": make_elf(None, ["libubox.so", "libc.so"])}, {})}
        errors = us.check_set(base_set(), others=others)
        self.assertTrue(any(e.startswith("[process] rpcd would load libubox twice") for e in errors), errors)

    def test_process_follows_symlinks(self):
        # rpcd-mod-luci dlopen()s usr/lib/libiwinfo.so, a link to the versioned file
        lib = f"usr/lib/libiwinfo.so.{us.IWINFO}"
        others = {"iw": ({lib: make_elf(f"libiwinfo.so.{us.IWINFO}", ["libubox.so"])},
                         {"usr/lib/libiwinfo.so": f"libiwinfo.so.{us.IWINFO}"})}
        errors = us.check_set(base_set(), others=others)
        self.assertTrue(any("rpcd would load libubox twice" in e for e in errors), errors)


class TestManifest(unittest.TestCase):
    def test_versions_resolve_for_every_package(self):
        vers = us.source_versions()
        self.assertEqual(len(vers), 10)
        for name in us.PACKAGES:
            self.assertRegex(us.package_version(name, vers), r"^[0-9a-z][0-9A-Za-z.+~-]*$")

    def test_depends_are_internal_or_base(self):
        for name, (_, deps, _, _) in us.PACKAGES.items():
            for d in deps:
                self.assertTrue(d in us.PACKAGES or d == "liblua5.1.5", f"{name} -> {d}")

    def test_path_glob(self):
        self.assertTrue(us.path_glob("usr/lib/rpcd/file.so", "usr/lib/rpcd/*.so"))
        self.assertFalse(us.path_glob("usr/lib/rpcd/x/file.so", "usr/lib/rpcd/*.so"))

    def test_service_file_modes(self):
        self.assertEqual(us.file_mode("etc/init.d/uhttpd", 0o644), 0o755)
        self.assertEqual(us.file_mode("etc/config/rpcd", 0o644), 0o600)
        self.assertEqual(us.file_mode("usr/share/rpcd/acl.d/unauthenticated.json", 0o644), 0o644)


if __name__ == "__main__":
    unittest.main(verbosity=2)
