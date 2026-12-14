#!/usr/bin/env python3
"""Unit tests for tools/abi_check.py and the --lib-ipk spec of tools/build_packages.py."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
sys.path.insert(0, TOOLS)

import abi_check as a  # noqa: E402
import build_packages as bp  # noqa: E402

READELF = """\
Symbol table for image contains 4 entries:
   Num:    Value  Size Type    Bind   Vis      Ndx Name
     0: 00000000     0 NOTYPE  LOCAL  DEFAULT  UND
     4: 00008bc8   328 FUNC    GLOBAL DEFAULT   12 gzclose_w@@ZLIB_1.2.3.5
     5: 00000000     0 FUNC    GLOBAL DEFAULT  UND memcpy
     6: 00000000     0 OBJECT  GLOBAL DEFAULT  ABS ZLIB_1.2.0
     7: 00001234    12 FUNC    LOCAL  DEFAULT   12 internal
"""


class TestAbiCheck(unittest.TestCase):
    def test_exported_symbols(self):
        self.assertEqual(a.exported_symbols(READELF), {"gzclose_w@@ZLIB_1.2.3.5", "ZLIB_1.2.0"})

    def test_superset_passes(self):
        base = ["ZLIB_1.2.0", "adler32", "crc32@@ZLIB_1.2.0"]
        self.assertEqual(a.compare(base, ["adler32", "crc32@@ZLIB_1.2.0", "new@@ZLIB_1.3"]), ([], [], 1))

    def test_version_definition_symbol_is_ignored(self):
        # A newer linker may not emit the ABS version symbol: not an ABI break.
        self.assertEqual(a.compare(["ZLIB_1.2.0", "crc32@@ZLIB_1.2.0"], ["crc32@@ZLIB_1.2.0"]), ([], [], 0))

    def test_missing_and_version_change_fail(self):
        missing, mismatched, _ = a.compare(["adler32", "crc32@@ZLIB_1.2.0"], ["crc32@@ZLIB_1.2.9"])
        self.assertEqual(missing, ["adler32"])
        self.assertEqual(len(mismatched), 1)

    def test_baselines_are_text_and_named_by_soname(self):
        d = os.path.join(TOOLS, "abi")
        names = sorted(os.listdir(d))
        self.assertIn("libz.so.1.syms", names)
        self.assertIn("libnl-3.so.200.syms", names)
        for n in names:
            data = open(os.path.join(d, n), "rb").read()
            self.assertNotIn(b"\x00", data)
            self.assertTrue(n.endswith(".syms"))
            self.assertGreater(len(a.read_baseline(os.path.join(d, n))), 10)


class TestLibSpec(unittest.TestCase):
    def test_parse(self):
        f = bp.parse_lib_spec("package=zlib,version=1.3.2-1,depends=libc,soname=libz.so.1,lib=/x/libz.so.1.3.2")
        self.assertEqual(f["package"], "zlib")
        self.assertEqual(f["soname"], "libz.so.1")

    def test_soname_must_match_file(self):
        with self.assertRaises(ValueError):
            bp.parse_lib_spec("package=zlib,version=1,soname=libz.so.1,lib=/x/libfoo.so.1")
        with self.assertRaises(ValueError):
            bp.parse_lib_spec("package=zlib,version=1,lib=/x/libz.so.1.3.2")


if __name__ == "__main__":
    unittest.main()
