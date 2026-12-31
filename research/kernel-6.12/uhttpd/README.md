# The web server of the image: failed logins, gzip, and security headers

`100-ubus-limit-failed-logins.patch` changes OpenWrt's `uhttpd` (`ubus.c`).
`101-serve-precompressed-gz-and-headers.patch` (`T241`, image 18) adds pre-compressed `.gz` static asset serving (`file.c`, paired with `tools/minify_pro.py --gzip`) and HTTP security headers (`client.c`: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, plus `Strict-Transport-Security: max-age=31536000` over TLS only). `port/apply.sh` puts both in the package.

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
A certificate and its key are two files, and the power can go between them. `i29acme` and `/pro/` write both beside the ones in use, then rename them;
[`files/etc/init.d/i29-cert`](../files/etc/init.d/i29-cert), just before the web server at each start, finishes a change that was cut in the middle or drops one that had not begun
(tests: `src/acme/test_i29acme.c` and [`https612_it.sh`](../../../tests/integration/https612_it.sh)).

## How it was tested

On a PC, not on the i29. [`test_login_limit.py`](test_login_limit.py) asks the real `uhttpd`, `rpcd` and `ubusd`, compiled for the PC from the sources of a built port by
[`test_login_limit.sh`](test_login_limit.sh). The build of the image does it each time (T196), with 4 and 8 seconds instead of 60 and 900. It fails without the patch, with six
tries instead of five, and with 200 tries of new IPv6 addresses instead of 20.

```sh
# In a container with gcc, cmake, python3 and iproute2, for example the one of the step "passwords cannot be tried without end" of the workflow. One minute
docker run --rm --network none --cap-add NET_ADMIN --sysctl net.ipv6.conf.all.disable_ipv6=0 -v "$PWD:$PWD:ro" -w "$PWD" bench \
	sh i29/research/kernel-6.12/uhttpd/test_login_limit.sh port 4 8		# without "4 8": the times of the image
```

On 2026-12-23 it also passed in OpenWrt 25.12.7 for x86-64, started by its own `procd`.

The image itself is checked by [`tests/vm/i29_upgrade_paths.py`](../../../tests/vm/i29_upgrade_paths.py), step `main612`: the big-endian
MIPS programs, in a virtual i29.
