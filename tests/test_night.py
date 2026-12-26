#!/usr/bin/env python3
"""Tests for tools/hwtest/night.sh (T230) using fake /sys files and provoked faults."""

import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "hwtest" / "night.sh"


def make_env(td: Path):
    sysroot = td / "sysroot"
    dp = sysroot / "sys/bus/platform/drivers/grx500-datapath/1e700000.datapath"
    mp = sysroot / "sys/module/grx500_datapath/parameters"
    wp = sysroot / "sys/module/wave600_wifi/parameters"
    ra = sysroot / "sys/devices/platform/switch"
    for p in (
        dp,
        mp,
        wp,
        ra,
        sysroot / "sys/class/net/lan0",
        sysroot / "sys/class/net/lan1",
        sysroot / "sys/class/net/phy0-ap0",
        sysroot / "sys/class/net/phy1-ap0",
        sysroot / "sys/class/thermal/thermal_zone0",
        sysroot / "sys/class/hwmon/hwmon0",
        sysroot / "proc",
    ):
        p.mkdir(parents=True, exist_ok=True)

    (dp / "rx_csum").write_text("mode=0 other=0 unverified=0 good=100 bad=0 missed=0 false_alarm=0\n")
    (mp / "rx_prefetch").write_text("N\n")
    (mp / "tx_short_sync").write_text("N\n")
    (mp / "copy_prepare").write_text("0\n")
    (wp / "stats_period").write_text("0\n")
    (wp / "tx_frames").write_text("0\n")
    (dp / "short_path").write_text("0\n")
    (dp / "shortcut").write_text("0\n")
    (ra / "right_auto").write_text("state=off known=0 written=0 to=\n")
    (sysroot / "sys/class/net/lan0/carrier").write_text("1\n")
    (sysroot / "sys/class/net/lan1/carrier").write_text("1\n")
    (sysroot / "sys/class/thermal/thermal_zone0/temp").write_text("67000\n")
    (sysroot / "sys/class/hwmon/hwmon0/temp1_input").write_text("58000\n")
    (sysroot / "proc/meminfo").write_text("MemAvailable: 28000 kB\n")

    dmesg_file = td / "dmesg.txt"
    dmesg_file.write_text("[    0.0] Linux version 6.12\n")
    dmesg_bin = td / "fake_dmesg.sh"
    dmesg_bin.write_text(f"#!/bin/sh\ncat '{dmesg_file}'\n")
    dmesg_bin.chmod(0o755)

    gro_file = td / "gro.txt"
    gro_file.write_text("lan0=on\nlan1=on\n")
    ethtool_bin = td / "fake_ethtool.sh"
    ethtool_bin.write_text(
        f"""#!/bin/sh
if [ "$1" = "-k" ]; then
  v=$(awk -F= -v i="$2" '$1==i{{print $2}}' '{gro_file}')
  echo "generic-receive-offload: $v"
elif [ "$1" = "-K" ]; then
  tmp='{gro_file}.tmp'
  awk -F= -v i="$2" -v v="$4" 'BEGIN{{OFS="="}} $1==i{{$2=v}} {{print}}' '{gro_file}' > "$tmp" && mv "$tmp" '{gro_file}'
fi
"""
    )
    ethtool_bin.chmod(0o755)

    env = os.environ.copy()
    env.update(
        {
            "I29_SYSROOT": str(sysroot),
            "NIGHT_LOG": str(td / "night.log"),
            "NIGHT_PID": str(td / "night.pid"),
            "NIGHT_INTERVAL": "1",
            "NIGHT_SECONDS": "3",
            "NIGHT_DMESG_CMD": str(dmesg_bin),
            "NIGHT_ETHTOOL_CMD": str(ethtool_bin),
        }
    )
    return env, sysroot, dp, mp, wp, ra, dmesg_file, gro_file


def assert_restored(dp, mp, wp, ra, gro_file, log_text, expected_reason):
    assert expected_reason in log_text, f"missing {expected_reason!r} in:\n{log_text}"
    assert (mp / "rx_prefetch").read_text().strip() == "N"
    assert (mp / "tx_short_sync").read_text().strip() == "N"
    assert (mp / "copy_prepare").read_text().strip() == "0"
    assert (wp / "stats_period").read_text().strip() == "0"
    assert (ra / "right_auto").read_text().strip() == "off"
    assert "mode=0" in (dp / "rx_csum").read_text() or (dp / "rx_csum").read_text().strip() == "0"
    assert "lan0=on" in gro_file.read_text() and "lan1=on" in gro_file.read_text()
    # Forbidden knobs never touched
    assert (wp / "tx_frames").read_text().strip() == "0"
    assert (dp / "short_path").read_text().strip() == "0"
    assert (dp / "shortcut").read_text().strip() == "0"


def test_morning_complete():
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        env, _, dp, mp, wp, ra, _, gro = make_env(td)
        env["NIGHT_SECONDS"] = "2"
        rc = subprocess.run(["sh", str(SCRIPT), "run"], env=env, check=False).returncode
        log = (td / "night.log").read_text()
        assert rc == 0, log
        assert "enabled T199 switches" in log
        assert_restored(dp, mp, wp, ra, gro, log, "reason=morning_complete")


def test_fault_triggers_restore(name, mutate, expected_reason):
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        env, sysroot, dp, mp, wp, ra, dmesg_file, gro = make_env(td)
        env["NIGHT_SECONDS"] = "15"
        proc = subprocess.Popen(["sh", str(SCRIPT), "run"], env=env)
        try:
            time.sleep(0.5)
            mutate(sysroot, dp, dmesg_file)
            rc = proc.wait(timeout=6)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=3)
        log = (td / "night.log").read_text()
        assert rc != 0, f"{name}: expected non-zero rc, log:\n{log}"
        assert_restored(dp, mp, wp, ra, gro, log, expected_reason)


def test_stop_signal():
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        env, _, dp, mp, wp, ra, _, gro = make_env(td)
        env["NIGHT_SECONDS"] = "15"
        proc = subprocess.Popen(["sh", str(SCRIPT), "run"], env=env)
        time.sleep(0.5)
        proc.send_signal(signal.SIGTERM)
        rc = proc.wait(timeout=5)
        log = (td / "night.log").read_text()
        assert rc == 0, log
        assert_restored(dp, mp, wp, ra, gro, log, "reason=signal")


def main():
    test_morning_complete()
    test_fault_triggers_restore(
        "APP_FATAL",
        lambda s, dp, dm: dm.write_text(dm.read_text() + "[10.0] APP_FATAL assert\n"),
        "reason=firmware_fault",
    )
    test_fault_triggers_restore(
        "RECOVERY",
        lambda s, dp, dm: dm.write_text(dm.read_text() + "[10.0] RECOVERY triggered\n"),
        "reason=firmware_fault",
    )
    test_fault_triggers_restore(
        "kernel WARNING",
        lambda s, dp, dm: dm.write_text(dm.read_text() + "[10.0] WARNING: CPU: 0 test\n"),
        "reason=kernel_warning",
    )
    test_fault_triggers_restore(
        "rx_csum bad",
        lambda s, dp, dm: (dp / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=1 missed=0 false_alarm=0\n"),
        "reason=rx_csum_error",
    )
    test_fault_triggers_restore(
        "rx_csum missed",
        lambda s, dp, dm: (dp / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=0 missed=1 false_alarm=0\n"),
        "reason=rx_csum_error",
    )
    test_fault_triggers_restore(
        "network stopped",
        lambda s, dp, dm: (
            (s / "sys/class/net/lan0/carrier").write_text("0\n"),
            (s / "sys/class/net/lan1/carrier").write_text("0\n"),
        ),
        "reason=network_stopped",
    )
    test_stop_signal()
    print("night.sh tests: 8/8 OK")


if __name__ == "__main__":
    main()
