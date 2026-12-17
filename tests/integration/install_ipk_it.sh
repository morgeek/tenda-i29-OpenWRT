#!/bin/sh
# install_ipk.sh conffile test under BusyBox (fresh throwaway container).
set -e
cd /src
DB=packages/dropbear_2026.95-1_mips_mips32.ipk
DM=packages/optional/dnsmasq_2.90-1_mips_mips32.ipk
fail=0

sh -n tools/install_ipk.sh && echo "sh -n OK"

# 1. First install (no --keep-conf): package defaults written
sh tools/install_ipk.sh "$DB" "$DM" >/dev/null
grep -q "PasswordAuth 'on'" /etc/config/dropbear || { echo "FAIL: default dropbear config missing"; fail=1; }

# 2. Admin hardens SSH and customises DHCP
sed -i "s/PasswordAuth 'on'/PasswordAuth 'off'/" /etc/config/dropbear
echo "# custom lease" >> /etc/config/dhcp

# 3. Re-install with --keep-conf: customisations survive, defaults saved as -opkg
sh tools/install_ipk.sh --keep-conf "$DB" "$DM"
grep -q "PasswordAuth 'off'" /etc/config/dropbear || { echo "FAIL: --keep-conf reverted dropbear hardening"; fail=1; }
grep -q "custom lease" /etc/config/dhcp || { echo "FAIL: --keep-conf reverted dhcp"; fail=1; }
grep -q "PasswordAuth 'on'" /etc/config/dropbear-opkg || { echo "FAIL: dropbear-opkg not written"; fail=1; }
[ -x /usr/sbin/dropbear ] || { echo "FAIL: binary not installed"; fail=1; }

# 3b. The installed init script keeps SSH off IPv6 (no ip6tables on the stock system) unless an Interface is set
eval "$(sed -n '/^append_ports()/,/^}/p' /etc/init.d/dropbear)"
procd_append_param() { shift; echo "$*"; }
[ "$(append_ports "" 22)" = "-p 0.0.0.0:22" ] || { echo "FAIL: dropbear would listen on IPv6"; fail=1; }
[ "$(append_ports "192.168.1.7" 22)" = "-p 192.168.1.7:22" ] || { echo "FAIL: dropbear Interface option broken"; fail=1; }

# 4. Unchanged conffile: no spurious -opkg
sh tools/install_ipk.sh --keep-conf packages/optional/https-dns-proxy_2021-09-27-1_mips_mips32.ipk >/dev/null
sh tools/install_ipk.sh --keep-conf packages/optional/https-dns-proxy_2021-09-27-1_mips_mips32.ipk >/dev/null
[ ! -e /etc/config/https-dns-proxy-opkg ] || { echo "FAIL: spurious -opkg for unchanged conffile"; fail=1; }
ls /tmp | grep -q "^i29_ipk\." && { echo "FAIL: temp dir leaked"; fail=1; }

# 5. Without --keep-conf the old (first-deploy) behaviour is unchanged
sh tools/install_ipk.sh "$DB" >/dev/null
grep -q "PasswordAuth 'on'" /etc/config/dropbear || { echo "FAIL: plain install should overwrite"; fail=1; }

[ "$fail" = 0 ] && echo "install_ipk conffile test PASSED" || { echo "install_ipk conffile test FAILED"; exit 1; }
