# The web server of the image: failed logins

`100-ubus-limit-failed-logins.patch` changes OpenWrt's `uhttpd` (`ubus.c`). `port/apply.sh` puts it in the package, so every image
has it.

| | |
|---|---|
| Five wrong passwords in a row from an address | Checked as before |
| The next ones | One per minute, until the address logs in or stops for 15 minutes. The others get the error `-32004`, even with the right password |
| Many tries in one request, or on many connections | The same five |
| New IPv6 addresses | Also share 20 tries per minute, because a host can take any number of them |
| Other addresses, and sessions already open | Not concerned |

`/pro/` says it in words ("Too many wrong passwords from this device…"). SSH is not concerned: a way in stays open.
The count is in the memory of the web server: `/etc/init.d/uhttpd restart` over SSH clears it.

Together with it, `/pro/` opens over HTTPS: [`files/etc/uci-defaults/93-i29-https`](../files/etc/uci-defaults/93-i29-https) and
[`files/etc/init.d/i29-https`](../files/etc/init.d/i29-https). The second one replaces a certificate only when
a web server started beside the real one has refused it too.

## How it was tested

On a PC, 2026-12-23, not on the i29. `test_login_limit.py` against the real `uhttpd`, `rpcd` and `procd` of OpenWrt 25.12.7 (x86-64), with
the patched programs built from the port's own `uhttpd` sources. Without the patch the same test fails.

```sh
# uhttpd and uhttpd_ubus.so: "make package/uhttpd/compile" in openwrt/sdk:x86-64-25.12.0, with this patch in the package
C=$(docker run -d --network none --cap-add NET_ADMIN --sysctl net.ipv6.conf.all.disable_ipv6=0 openwrt/rootfs:x86-64-25.12.7 /sbin/init)
sleep 15
docker cp uhttpd "$C:/usr/sbin/uhttpd"; docker cp uhttpd_ubus.so "$C:/usr/lib/uhttpd_ubus.so"
docker exec "$C" sh -c 'printf "Right-Pass-1\nRight-Pass-1\n" | passwd root; uci set uhttpd.main.max_connections=400; uci commit uhttpd
	/etc/init.d/uhttpd restart; for i in $(seq 1 30); do ip -6 addr add fd29::$i/128 dev lo; done'
docker run --rm --network "container:$C" -v "$PWD:/t:ro" python:3 python3 -B /t/test_login_limit.py     # about 2 minutes
docker rm -f "$C"
```

The time after which the count is forgotten (15 minutes) was tested on a build with shorter times: `test_login_limit.py 4 8`.

The image itself is checked by [`tests/vm/i29_upgrade_paths.py`](../../../tests/vm/i29_upgrade_paths.py), step `main612`: the big-endian
MIPS programs, in a virtual i29.
