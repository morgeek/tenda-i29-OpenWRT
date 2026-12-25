#!/usr/bin/env python3
"""Generate the WAVE600 message-ID translation table for gen6b (i29) firmware.

The community wave600 driver (OpenWrt xrx500 port) uses the message numbering of the
TP-Link AX50 firmware (iwlwav ugw-8.4.1 lineage). The i29 firmware (6.1.1.72, chip 0x0910) uses
the ugw_8.4.2 numbering (docs/reference/WAV600_GEN6B_STUDY.md section 6, confirmed in the stock mtlk.ko).

This script maps every WAVE600_UM_* / WAVE600_MC_* macro of the driver to the index of the same
message in the ugw_8.4.2 `_UMI_Msgs` enum, by name, and writes a C header with:
  wave600_gen6b_idx[old_index] = new_index   (0xff: the message does not exist in 8.4.2)
The translation is applied to the low byte (message index) of MAN and DBG messages only.

Usage: gen_msg_ids.py <driver wave600_ipc.h> <ugw_8.4.2 mhi_umi.h> <out.h>
"""
import re
import sys

# Driver macro (without WAVE600_ and the _REQ/_CFM/_IND suffix) -> vendor enum entry, where the
# driver name differs from the vendor macro name.
ALIASES = {
    # same message, other name in the vendor headers (checked against ugw-8.4.1 at the old index)
    "UM_MAN_HDK_ANT_CONFIG": "UMI_MAN_HDK_SET_ANT_CONFIG",          # 8.4.1 0x7e
    "MC_MAN_HDK_ANT_CONFIG": "UMI_MAN_HDK_SET_ANT_CONFIG",
    "UM_MAN_DOWNLOAD_PROG_MODEL_ANT_TX": "UMI_MAN_HDK_DOWNLOAD_PROGMODEL_ANT_DEPENDENT_TX",  # 0x80
    "MC_MAN_DOWNLOAD_PROG_MODEL_ANT_TX": "UMI_MAN_HDK_DOWNLOAD_PROGMODEL_ANT_DEPENDENT_TX",
    "UM_MAN_DOWNLOAD_PROG_MODEL_ANT_RX": "UMI_MAN_HDK_DOWNLOAD_PROGMODEL_ANT_DEPENDENT_RX",  # 0x81
    "MC_MAN_DOWNLOAD_PROG_MODEL_ANT_RX": "UMI_MAN_HDK_DOWNLOAD_PROGMODEL_ANT_DEPENDENT_RX",
    "UM_MAN_SET_AFE_CAL_DATA": "UMI_MAN_SET_AFE_CALIBRATION_DATA",  # 0x59
    "MC_MAN_SET_AFE_CAL_DATA": "UMI_MAN_SET_AFE_CALIBRATION_DATA",
    "UM_MAN_GET_STATISTICS_TABLE": "UMI_MAN_GET_STATISTICS",        # 0x2e
    "MC_MAN_GET_STATISTICS_TABLE": "UMI_MAN_GET_STATISTICS",
    "UM_MAN_PHY_STATUS": "UMI_MAN_PVT_READ",                        # 8.4.1 0x0f = PVT_READ
    "MC_MAN_PHY_STATUS": "UMI_MAN_PVT_READ",
}
# Driver macros whose name is not the vendor's and must win over a same-named vendor macro.
PREFER_ALIAS = {"UM_MAN_HDK_ANT_CONFIG", "MC_MAN_HDK_ANT_CONFIG"}

# Driver messages whose AX50 value does not match ugw-8.4.1 (study section 5.2) are mapped by
# name like the others; listed here only to document that their old value is AX50-specific.
AX50_SPECIFIC = {"UM_MAN_SET_REG_DOMAIN_CONFIG", "UM_MAN_GET_STATISTICS_DATA"}


def strip_comments(s: str) -> str:
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    return re.sub(r"//[^\n]*", "", s)


def parse_enum(text: str) -> dict:
    body = re.search(r"typedef enum _UMI_Msgs\s*\{(.*?)\}", strip_comments(text), re.S).group(1)
    idx, out = -1, {}
    for item in body.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" in item:
            name, val = [x.strip() for x in item.split("=", 1)]
            idx = out[val] if val in out else int(val, 0)
        else:
            name = item
            idx += 1
        out[name] = idx
    return out


def parse_vendor_macros(text: str) -> dict:
    """UM_/MC_ macro name -> enum entry, e.g. UM_MAN_SET_KEY_REQ -> UMI_MAN_SET_KEY."""
    out = {}
    for m in re.finditer(r"#define\s+((?:UM|MC)_\w+)\s+UMI_MSG_\w+\(\s*(\w+)\s*\)", text):
        out[m.group(1)] = m.group(2)
    return out


def parse_driver(text: str) -> list:
    """(macro without WAVE600_, old index) for every request/confirm/indication macro."""
    out = []
    for m in re.finditer(r"#define\s+WAVE600_((?:UM|MC)_\w+)\s+WAVE600_UMI_MSG_\w+\((0x[0-9A-Fa-f]+)\)", text):
        out.append((m.group(1), int(m.group(2), 16)))
    for m in re.finditer(r"#define\s+WAVE600_((?:UM|MC)_\w+_IND)\s+WAVE600_UMI_MSG\([^,]+,[^,]+,\s*(0x[0-9A-Fa-f]+)\)", text):
        out.append((m.group(1), int(m.group(2), 16)))
    return out


def base(name: str) -> str:
    return re.sub(r"_(REQ|CFM|IND|RES)$", "", name)


def main() -> int:
    drv, vend, outp = sys.argv[1:4]
    enum = parse_enum(open(vend, encoding="latin-1").read())
    vmac = parse_vendor_macros(open(vend, encoding="latin-1").read())
    rows, missing, table = [], [], {}
    for name, old in parse_driver(open(drv, encoding="utf-8").read()):
        entry = ALIASES.get(base(name)) if base(name) in PREFER_ALIAS else (vmac.get(name) or ALIASES.get(base(name)))
        if entry is None:
            # try the other direction prefix (driver uses MC_ for a vendor UM_ and vice versa)
            for alt in (name.replace("MC_", "UM_", 1), name.replace("UM_", "MC_", 1)):
                entry = entry or vmac.get(alt)
        if entry is None and ("UMI_" + base(name).split("_", 1)[1]) in enum:
            entry = "UMI_" + base(name).split("_", 1)[1]
        new = enum.get(entry) if entry else None
        if old in table and table[old] != (new if new is not None else 0xFF):
            raise SystemExit(f"conflict for old index 0x{old:02x}: {name}")
        table[old] = new if new is not None else 0xFF
        rows.append((name, old, entry, new))
        if new is None:
            missing.append(name)
    with open(outp, "w", newline="\n") as f:
        f.write("/* SPDX-License-Identifier: GPL-2.0 */\n/* Generated by research/kernel-6.12/wave600-gen6b/gen_msg_ids.py: do not edit. */\n")
        f.write("/* AX50 (ugw-8.4.1 lineage) message index -> i29 gen6b (ugw_8.4.2) index; 0xff = absent. */\n")
        f.write("#ifndef __WAVE600_GEN6B_IDS_H__\n#define __WAVE600_GEN6B_IDS_H__\n\n")
        f.write("static const u8 wave600_gen6b_idx[256] = {\n\t[0 ... 255] = 0xff,\n")
        for old in sorted(table):
            names = sorted({base(n) for n, o, _, _ in rows if o == old})
            f.write(f"\t[0x{old:02x}] = 0x{table[old]:02x}, /* {' / '.join(names)} */\n")
        f.write("};\n\n#endif\n")
    for name, old, entry, new in rows:
        print(f"{name:45s} 0x{old:02x} -> {('0x%02x' % new) if new is not None else 'ABSENT'}  ({entry})")
    print(f"{len(rows)} macros, {len(missing)} absent in 8.4.2: {' '.join(sorted({base(n) for n in missing}))}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
