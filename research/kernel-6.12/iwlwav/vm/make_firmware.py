#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The files of /lib/firmware for the simulated chip, so that the CI needs no file of the i29 nor of MaxLinear:

- the firmware files of both drivers, with their names and no content of the vendors (the simulated chip runs none);
- ProgModel files of the i29's sizes, zeros (the drivers copy them to the chip without reading them);
- cal_wlan0.bin, the synthetic calibration file of tests/test_wav600_cal_check.py;
- PSD.bin (platform data of the chip), synthetic: one platform block for chip 0x0910 and the board of the synthetic calibration file (tests/test_wav600_cal_check.py,
type 0x61, revision 'E'), with the single fields the drivers read, and the two tables plan B cannot do without: power
limits per region and channel (made-up values: the simulated chip has no radio), and the antennas of each band, two per
radio as on the i29 (0x05 for 2.4 GHz, 0x0A for 5 GHz, docs/history/FIRST_BOOT_ODDS_6.12.md W4): without it plan B gives each
radio the four antennas of the card, a configuration of this chip it refuses. Little-endian words, as the drivers expect.

    python3 make_firmware.py <folder>
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "tests"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "..", "tools", "wav600_cal_check"))
import test_wav600_cal_check as cal  # noqa: E402

FIRMWARE = (("ap_ram_gen6b_wrx_600b_real_phy.bin", 1572864),       # plan A, the i29's firmware names
            ("host_interface_gen6b_dc_mode0.bin", 12288),
            ("ap_ram_gen6b_cdb_wrx_600b_real_phy.bin", 1572864),   # plan B, MaxLinear's
            ("tx_sender_gen6b.bin", 62464),
            ("rx_handler_gen6b.bin", 16384),
            ("host_interface_gen6b.bin", 12288),
            ("ProgModel_gen6b_Common.bin", 56000),
            ("ProgModel_gen6b_Ant_Tx.bin", 8000),
            ("ProgModel_gen6b_Ant_Rx.bin", 16000))

PLATFORM = 0xAAAA5555
TABLE = 0x66669999
POWER_LIMITS = 0x010000          # field id of the regulatory table (kept by the driver, not sent to the firmware)
ANT_MASK_PER_CHANNEL = 0x2A0000
REGIONS = (0x30, 0x10)           # REGD_CODE_ETSI (France), REGD_CODE_FCC: mhi_umi_propr.h of the driver
FIELDS = (
    (0x01, 0x0910),     # chip id
    (0x02, 0),          # chip revision
    (0x03, 0),          # chip type
    (0x0B, 0x61),       # board type   (Card ID of the calibration file)
    (0x0C, ord("E")),   # board revision
    (0x04, 1),          # 2.4 GHz
    (0x05, 1),          # 5 GHz
    (0x06, 0x0F),       # transmit antennas
    (0x07, 0x0F),       # receive antennas
    (0x08, 0x55),
    (0x09, 0x55),
    (0x0A, 1),
    (0x0D, 0),
)


def power_table():
    """Rows: region, centre of the channel in MHz (20, 40 or 80 MHz wide), width, mode (0 legacy, 1 HT and later), limit.
    Every centre a channel of 1-13 or 36-48 can have, at every width."""
    rows = []
    for region in REGIONS:
        for mhz in range(2412, 2473, 5):
            rows += [(region, mhz, 20, 0, 160), (region, mhz, 20, 1, 160), (region, mhz, 40, 1, 160)]
        for mhz in range(5170, 5251, 10):
            rows += [(region, mhz, 20, 0, 160)] + [(region, mhz, width, 1, 160) for width in (20, 40, 80)]
    return [TABLE, len(rows), 5] + [v for row in rows for v in row]


def antenna_table():
    """Rows: first channel no longer covered, antenna mask."""
    rows = ((15, 0x05), (200, 0x0A))
    return [TABLE, len(rows), 2] + [v for row in rows for v in row]


def psd():
    tables = ((POWER_LIMITS, power_table()), (ANT_MASK_PER_CHANNEL, antenna_table()))
    words = [1, 0, 0, PLATFORM, len(FIELDS) + len(tables), 2]   # version, revision hash; the block, its rows, 2 columns
    for field in FIELDS:
        words += field
    offset = (len(words) + 2 * len(tables)) * 4                 # the tables follow the block
    for field, table in tables:
        words += [field, offset]
        offset += len(table) * 4
    for _, table in tables:
        words += table
    return struct.pack("<%dI" % len(words), *words)


def main(folder):
    os.makedirs(folder, exist_ok=True)
    files = {name: name.encode().ljust(size, b"\0") for name, size in FIRMWARE}
    files["PSD.bin"] = psd()
    files["cal_wlan0.bin"] = cal.image(*cal.GOOD, crc=True)
    for name, data in files.items():
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(data)
    print("%d files in %s" % (len(files), folder))


if __name__ == "__main__":
    main(sys.argv[1])
