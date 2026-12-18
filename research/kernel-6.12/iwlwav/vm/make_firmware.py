#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""The files of /lib/firmware for the simulated chip, so that the CI needs no file of the i29 nor of MaxLinear:

- the firmware files of both drivers, with their names and no content of the vendors (the simulated chip runs none);
- ProgModel files of the i29's sizes, zeros (the drivers copy them to the chip without reading them);
- cal_wlan0.bin, the synthetic calibration file of tests/test_wav600_cal_check.py;
- PSD.bin (platform data of the chip), synthetic: one platform block for chip 0x0910 and the board of the synthetic calibration file (tests/test_wav600_cal_check.py,
type 0x61, revision 'E'), with the single fields the drivers read, and no table (no antenna or power tables: the
simulated chip has no radio). Little-endian words, as the drivers expect.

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


def psd():
    words = [1, 0, 0, PLATFORM, len(FIELDS), 2]           # version, revision hash; the block, its rows, 2 columns
    for field in FIELDS:
        words += field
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
