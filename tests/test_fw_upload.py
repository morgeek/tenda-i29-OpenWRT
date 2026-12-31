#!/usr/bin/env python3
"""Unit tests for the gates of luci-app-i29-pro/www/cgi-bin/fw-upload and fw-download."""
import os
import pathlib
import stat
import subprocess
import tempfile

CGI = pathlib.Path(__file__).resolve().parents[1] / "luci-app-i29-pro" / "www" / "cgi-bin" / "fw-upload"
DOWNLOAD = CGI.with_name("fw-download")


def run_cgi(env_extra, body=b"", ubus_allow=False, tmp_avail_kb=32768, cgi=CGI):
    with tempfile.TemporaryDirectory() as td:
        bin_dir = pathlib.Path(td)
        ubus = bin_dir / "ubus"
        ubus.write_text(
            "#!/bin/sh\n"
            + ('echo \'{"access":true}\'\n' if ubus_allow else 'echo \'{"access":false}\'\n')
        )
        ubus.chmod(ubus.stat().st_mode | stat.S_IEXEC)

        df = bin_dir / "df"
        df.write_text(
            "#!/bin/sh\n"
            "echo 'Filesystem 1K-blocks Used Available Use% Mounted on'\n"
            f"echo 'tmpfs 65536 0 {tmp_avail_kb} 0% /tmp'\n"
        )
        df.chmod(df.stat().st_mode | stat.S_IEXEC)

        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env['PATH']}"
        env.pop("HTTP_AUTHORIZATION", None)
        env.pop("CONTENT_LENGTH", None)
        env["REQUEST_METHOD"] = "POST"
        env.update(env_extra)
        r = subprocess.run(["sh", str(cgi)], input=body, env=env, capture_output=True, timeout=5)
        return r.stdout.decode("utf-8", errors="replace")


def test_get_rejected():
    out = run_cgi({"REQUEST_METHOD": "GET"})
    assert "Status: 405 Method Not Allowed" in out, out


def test_missing_auth_rejected():
    out = run_cgi({})
    assert "Status: 401 Unauthorized" in out, out


def test_malformed_sid_rejected():
    out = run_cgi({"HTTP_AUTHORIZATION": "Bearer not-hex"})
    assert "Status: 401 Unauthorized" in out, out


def test_denied_session_rejected():
    out = run_cgi({"HTTP_AUTHORIZATION": "Bearer " + "0" * 32}, ubus_allow=False)
    assert "Status: 403 Forbidden" in out, out


def test_size_bounds_rejected():
    out = run_cgi(
        {"HTTP_AUTHORIZATION": "Bearer " + "a" * 32, "CONTENT_LENGTH": "1024"},
        ubus_allow=True,
    )
    assert "Status: 400 Bad Request" in out, out
    out2 = run_cgi(
        {"HTTP_AUTHORIZATION": "Bearer " + "a" * 32, "CONTENT_LENGTH": "20000000"},
        ubus_allow=True,
    )
    assert "Status: 400 Bad Request" in out2, out2


def test_low_tmp_space_rejected():
    out = run_cgi(
        {"HTTP_AUTHORIZATION": "Bearer " + "a" * 32, "CONTENT_LENGTH": "8388608"},
        ubus_allow=True,
        tmp_avail_kb=4096,
    )
    assert "Status: 507 Insufficient Storage" in out, out


def test_low_mem_available_rejected():
    with tempfile.NamedTemporaryFile("w", delete=False) as mf:
        mf.write("MemTotal: 121752 kB\nMemAvailable: 12000 kB\n")
        mem_path = mf.name
    try:
        out = run_cgi(
            {
                "HTTP_AUTHORIZATION": "Bearer " + "a" * 32,
                "CONTENT_LENGTH": "8388608",
                "I29_MEMINFO": mem_path,
            },
            ubus_allow=True,
            tmp_avail_kb=32768,
        )
        assert "Status: 507 Insufficient Storage" in out and "MemAvailable" in out, out
    finally:
        os.unlink(mem_path)


def test_download_gates():
    """The same gates for the system that is read back (T260). What it sends: tests/integration/upgrade612_it.sh."""
    sid = {"HTTP_AUTHORIZATION": "Bearer " + "a" * 32}
    for env, allow, status in (
        ({"REQUEST_METHOD": "GET", **sid}, True, "405 Method Not Allowed"),
        ({}, True, "401 Unauthorized"),
        ({"HTTP_AUTHORIZATION": "Bearer not-hex"}, True, "401 Unauthorized"),
        (sid, False, "403 Forbidden"),
        (sid, True, "409 Conflict"),  # not an i29: nothing to send
    ):
        out = run_cgi(env, ubus_allow=allow, cgi=DOWNLOAD)
        assert out.startswith("Status: " + status) and '"ok":false' in out, (env, out)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS:", name)
