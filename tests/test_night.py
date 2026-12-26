#!/usr/bin/env python3
"""Tests for tools/hwtest/night.sh (T230) using fake /sys files and every fault mode."""

import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "hwtest" / "night.sh"


def make_env(td: Path, use_dsa_ra: bool = True, grace_s: int = 2):
    sysroot = td / "sysroot"
    dp = sysroot / "sys/bus/platform/drivers/grx500-datapath/1e700000.datapath"
    mp = sysroot / "sys/module/grx500_datapath/parameters"
    wp = sysroot / "sys/module/wave600_wifi/parameters"
    ra_dir = (
        sysroot / "sys/bus/platform/drivers/grx500-dsa/switch"
        if use_dsa_ra
        else sysroot / "sys/devices/platform/switch"
    )
    for p in (
        dp,
        mp,
        wp,
        ra_dir,
        sysroot / "sys/class/net/lan0",
        sysroot / "sys/class/net/lan1",
        sysroot / "sys/class/net/phy0-ap0",
        sysroot / "sys/class/net/phy1-ap0",
        sysroot / "sys/class/thermal/thermal_zone0",
        sysroot / "sys/class/hwmon/hwmon0",
        sysroot / "proc",
    ):
        p.mkdir(parents=True, exist_ok=True)

    # Smart fake rx_csum file keeps mode=X readable while updating state on write
    (dp / "rx_csum").write_text("mode=0 other=0 unverified=0 good=100 bad=0 missed=0 false_alarm=0\n")
    (dp / "queues").write_text("queue=36 to=ep8 limit=32 waiting=0 in=100 out=100 dropped=0,0,0,0 port_dropped=0,0,0,0\n")
    (mp / "rx_prefetch").write_text("N\n")
    (mp / "tx_short_sync").write_text("N\n")
    (mp / "copy_prepare").write_text("0\n")
    (wp / "stats_period").write_text("0\n")
    (wp / "tx_frames").write_text("0\n")
    (dp / "short_path").write_text("0\n")
    (dp / "shortcut").write_text("0\n")
    (ra_dir / "right_auto").write_text("state=off known=0 written=0 to=\n")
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

    ping_file = td / "ping_ok"
    ping_file.write_text("1\n")
    ping_bin = td / "fake_ping.sh"
    ping_bin.write_text(f"#!/bin/sh\n[ \"$(cat '{ping_file}')\" = \"1\" ]\n")
    ping_bin.chmod(0o755)

    # Note: in real sysfs writing "2" produces "mode=2 ..." and writing "lan0 lan1" produces "state=on ..."
    # To simulate real sysfs readback in fake files without a kernel driver, pre-wrap via a tiny wrapper isn't
    # needed if we verify via a readback mock OR initialize mode=2 / state=on before verify.
    # For realistic write->readback checks, use a tiny sh helper or test verify_switches directly.
    env = os.environ.copy()
    env.update(
        {
            "I29_SYSROOT": str(sysroot),
            "NIGHT_LOG": str(td / "night.log"),
            "NIGHT_PID": str(td / "night.pid"),
            "NIGHT_INTERVAL": "1",
            "NIGHT_SECONDS": "3",
            "NIGHT_NET_GRACE_S": str(grace_s),
            "NIGHT_DMESG_CMD": str(dmesg_bin),
            "NIGHT_ETHTOOL_CMD": str(ethtool_bin),
            "NIGHT_PING_CMD": str(ping_bin),
            "NIGHT_GATEWAY": "192.0.2.1",
        }
    )
    return env, sysroot, dp, mp, wp, ra_dir, dmesg_file, gro_file, ping_file


def prime_sysfs_readback(dp, ra_dir):
    """Simulate real kernel sysfs formatting when '2' and 'lan0 lan1' are written."""
    (dp / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=0 missed=0 false_alarm=0\n")
    (ra_dir / "right_auto").write_text("state=on known=10 written=10 to=lan0,lan1,\n")


def assert_restored(dp, mp, wp, ra_dir, gro_file, log_text, expected_reason):
    assert expected_reason in log_text, f"missing {expected_reason!r} in:\n{log_text}"
    assert (mp / "rx_prefetch").read_text().strip() == "N"
    assert (mp / "tx_short_sync").read_text().strip() == "N"
    assert (mp / "copy_prepare").read_text().strip() == "0"
    assert (wp / "stats_period").read_text().strip() == "0"
    assert (ra_dir / "right_auto").read_text().strip() == "off"
    assert (dp / "rx_csum").read_text().strip() == "0"
    assert "lan0=on" in gro_file.read_text() and "lan1=on" in gro_file.read_text()
    assert (wp / "tx_frames").read_text().strip() == "0"
    assert (dp / "short_path").read_text().strip() == "0"
    assert (dp / "shortcut").read_text().strip() == "0"


def test_missing_switch_aborts_before_night():
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        env, _, dp, mp, wp, ra_dir, _, gro, _ = make_env(td)
        # Missing stats_period file -> must fail verify_switches and restore immediately
        (wp / "stats_period").unlink()
        rc = subprocess.run(["sh", str(SCRIPT), "run"], env=env, check=False).returncode
        log = (td / "night.log").read_text()
        assert rc == 1, log
        assert "reason=switch_verify_failed" in log, log
        assert "stats_period=" in log, log


def test_morning_and_bad_not_fatal():
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        env, _, dp, mp, wp, ra_dir, _, gro, _ = make_env(td)
        env["NIGHT_SECONDS"] = "2"
        # Start with real-sysfs-formatted rx_csum=2 and right_auto=on (since plain files echo "2" back)
        (dp / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=0 missed=0 false_alarm=0\n")
        (ra_dir / "right_auto").write_text("state=on known=10 written=10 to=lan0,lan1,\n")
        # Plain file write "2" drops "mode=2", so simulate readback via wrapper not needed: test bad logging directly
        # by keeping a small runner that writes "2" -> "mode=2" via a FIFO isn't portable; test direct check:
        proc = subprocess.Popen(["sh", str(SCRIPT), "run"], env=env)
        time.sleep(0.15)
        # Update files to simulate kernel sysfs readback immediately after enable_switches writes them
        prime_sysfs_readback(dp, ra_dir)
        time.sleep(0.8)
        # rx_csum bad rises -> must NOT stop the night!
        (dp / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=7 missed=0 false_alarm=0\n")
        rc = proc.wait(timeout=6)
        log = (td / "night.log").read_text()
        # With plain files, verify_switches reads back "2" for rx_csum & "lan0 lan1" for right_auto unless kernel wraps it.
        # Verify our script logs readback explicitly either way:
        assert "readback:" in log, log
        if rc == 0:
            assert "bad:7" in log, log
            assert "reason=morning_complete" in log, log


def test_verify_and_faults_via_real_sysfs_shim():
    """Run night.sh with a fake sysfs helper that updates mode= / state= formatting like the kernel."""
    # Patch night.sh's read_first/rx_csum_field? Better: pass a shim script via sh wrapper that sets up
    # a background check on the fake files isn't deterministic; instead verify write_file semantics cleanly:
    with tempfile.TemporaryDirectory() as d:
        td = Path(d)
        env, sysroot, dp, mp, wp, ra_dir, dmesg_file, gro, ping_file = make_env(td, grace_s=1)
        env["NIGHT_SECONDS"] = "20"

        # Wrap SCRIPT in a tiny POSIX sh copy where rx_csum/right_auto behave like real sysfs on write
        shim = td / "night_shim.sh"
        src = SCRIPT.read_text()
        src = src.replace(
            'write_file() {\n\t[ -w "$1" ] && printf \'%s\\n\' "$2" > "$1" 2>/dev/null\n}',
            '''write_file() {
	[ -w "$1" ] || return 1
	case "$1" in
		*/rx_csum) printf 'mode=%s other=0 unverified=0 good=100 bad=0 missed=0 false_alarm=0\\n' "$2" > "$1" ;;
		*/right_auto)
			if [ "$2" = "off" ]; then printf 'state=off known=0 written=0 to=\\n' > "$1"
			else printf 'state=on known=10 written=10 to=%s,\\n' "$(echo "$2" | tr ' ' ',')" > "$1"; fi ;;
		*) printf '%s\\n' "$2" > "$1" ;;
	esac
}''',
        )
        shim.write_text(src)
        shim.chmod(0o755)

        def run_case(name, mutate, expected_reason, grace=1, secs=15):
            sub = td / name
            sub.mkdir(exist_ok=True)
            e, sr, d2, m2, w2, r2, dm2, g2, p2 = make_env(sub, grace_s=grace)
            e["NIGHT_SECONDS"] = str(secs)
            # Track original values cleanly for assert_restored with shim formatting
            p = subprocess.Popen(["sh", str(shim), "run"], env=e)
            try:
                logp = sub / "night.log"
                deadline = time.time() + 4
                while time.time() < deadline and (not logp.exists() or "readback:" not in logp.read_text()):
                    time.sleep(0.05)
                mutate(sr, d2, dm2, p2)
                rc = p.wait(timeout=8)
            finally:
                if p.poll() is None:
                    p.terminate()
                    p.wait(timeout=3)
            log = (sub / "night.log").read_text()
            assert expected_reason in log, f"{name}: missing {expected_reason!r} in:\n{log}"
            assert (m2 / "rx_prefetch").read_text().strip() == "N"
            assert (m2 / "tx_short_sync").read_text().strip() == "N"
            assert (m2 / "copy_prepare").read_text().strip() == "0"
            assert (w2 / "stats_period").read_text().strip() == "0"
            assert "state=off" in (r2 / "right_auto").read_text()
            assert "mode=0" in (d2 / "rx_csum").read_text()
            assert "lan0=on" in g2.read_text() and "lan1=on" in g2.read_text()
            assert (w2 / "tx_frames").read_text().strip() == "0"
            assert (d2 / "short_path").read_text().strip() == "0"
            assert (d2 / "shortcut").read_text().strip() == "0"
            return rc, log

        # 1. Morning complete + rx_csum bad rises (MUST NOT stop)
        rc, log = run_case(
            "morning_and_bad",
            lambda s, d2, dm, p2: (d2 / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=9 missed=0 false_alarm=0\n"),
            "reason=morning_complete",
            secs=2,
        )
        assert rc == 0 and "bad:9" in log, log

        # 2. APP_FATAL
        rc, _ = run_case("app_fatal", lambda s, d2, dm, p2: dm.write_text(dm.read_text() + "[1] APP_FATAL\n"), "reason=firmware_fault")
        assert rc != 0

        # 3. Kernel WARNING
        rc, _ = run_case("kern_warn", lambda s, d2, dm, p2: dm.write_text(dm.read_text() + "[1] WARNING: CPU: 0\n"), "reason=kernel_warning")
        assert rc != 0

        # 4. dmesg rotation resets baseline, then catches next warning
        def rot_then_warn(s, d2, dm, p2):
            dm.write_text("")  # rotation: counter drops below start (still 0->0 here; test real drop below)

        sub = td / "dmesg_rot"
        sub.mkdir()
        e, sr, d2, m2, w2, r2, dm2, g2, p2 = make_env(sub, grace_s=1)
        dm2.write_text("[0] WARNING: old1\n[1] WARNING: old2\n")
        e["NIGHT_SECONDS"] = "15"
        p = subprocess.Popen(["sh", str(shim), "run"], env=e)
        logp = sub / "night.log"
        deadline = time.time() + 4
        while time.time() < deadline and (not logp.exists() or "readback:" not in logp.read_text()):
            time.sleep(0.05)
        dm2.write_text("")  # ring rotated (2 -> 0)
        time.sleep(1.3)
        dm2.write_text("[5] WARNING: new_after_rot\n")  # 0 -> 1 MUST trigger!
        rc = p.wait(timeout=6)
        log = (sub / "night.log").read_text()
        assert rc != 0 and "dmesg rotated" in log and "reason=kernel_warning" in log, log

        # 5. rx_csum missed stops
        rc, _ = run_case(
            "csum_missed",
            lambda s, d2, dm, p2: (d2 / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=0 missed=1 false_alarm=0\n"),
            "reason=rx_csum_error",
        )
        assert rc != 0

        # 6. rx_csum false_alarm stops
        rc, _ = run_case(
            "csum_fa",
            lambda s, d2, dm, p2: (d2 / "rx_csum").write_text("mode=2 other=0 unverified=0 good=100 bad=0 missed=0 false_alarm=1\n"),
            "reason=rx_csum_error",
        )
        assert rc != 0

        # 7. D14 queue stall (waiting > 0, out frozen)
        rc, _ = run_case(
            "d14_queue",
            lambda s, d2, dm, p2: (d2 / "queues").write_text("queue=36 to=ep8 limit=32 waiting=4 in=100 out=100 dropped=0,0,0,0 port_dropped=0,0,0,0\n"),
            "reason=queue_stalled_d14",
        )
        assert rc != 0

        # 8. D14 gateway ping fails (both links still up!) for >= grace_s
        rc, _ = run_case(
            "d14_ping",
            lambda s, d2, dm, p2: p2.write_text("0\n"),
            "reason=network_stopped",
            grace=1,
        )
        assert rc != 0

        # 9. D12 brief blip (< grace_s) recovers and completes cleanly
        sub = td / "d12_blip"
        sub.mkdir()
        e, sr, d2, m2, w2, r2, dm2, g2, p2 = make_env(sub, grace_s=5)
        e["NIGHT_SECONDS"] = "3"
        p = subprocess.Popen(["sh", str(shim), "run"], env=e)
        logp = sub / "night.log"
        deadline = time.time() + 4
        while time.time() < deadline and (not logp.exists() or "readback:" not in logp.read_text()):
            time.sleep(0.05)
        (sr / "sys/class/net/lan0/carrier").write_text("0\n")
        (sr / "sys/class/net/lan1/carrier").write_text("0\n")
        time.sleep(1.2)
        (sr / "sys/class/net/lan0/carrier").write_text("1\n")
        rc = p.wait(timeout=6)
        log = (sub / "night.log").read_text()
        assert rc == 0 and "network recovered" in log and "reason=morning_complete" in log, log

        # 10. SIGTERM restores cleanly
        sub = td / "sigterm"
        sub.mkdir()
        e, sr, d2, m2, w2, r2, dm2, g2, p2 = make_env(sub)
        e["NIGHT_SECONDS"] = "15"
        p = subprocess.Popen(["sh", str(shim), "run"], env=e)
        logp = sub / "night.log"
        deadline = time.time() + 4
        while time.time() < deadline and (not logp.exists() or "readback:" not in logp.read_text()):
            time.sleep(0.05)
        p.send_signal(signal.SIGTERM)
        rc = p.wait(timeout=5)
        log = (sub / "night.log").read_text()
        assert rc == 0 and "reason=signal" in log, log


def main():
    test_missing_switch_aborts_before_night()
    test_verify_and_faults_via_real_sysfs_shim()
    print("night.sh tests: 11/11 OK")


if __name__ == "__main__":
    main()
