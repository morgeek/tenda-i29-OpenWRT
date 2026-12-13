#!/bin/sh
# Non-blocking PTR reverse-DNS resolver for LAN/Wi-Fi clients.
# Writes sanitized "ip|unix_ts|hostname" lines atomically to /tmp/i29_rdns.cache.

PATH=/usr/sbin:/usr/bin:/sbin:/bin
CACHE=/tmp/i29_rdns.cache
TMP="/tmp/i29_rdns.cache.$$"
MAX_CACHE_AGE=1800

[ "$#" -gt 0 ] || exit 0

DNS_SRV=$(uci -q get network.lan.dns 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i ~ /^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/) { print $i; exit }}')
GW_SRV=$(uci -q get network.lan.gateway 2>/dev/null | awk '/^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$/{print $1; exit}')
NOW=$(date +%s)

is_ipv4() {
	case "$1" in
		""|*[!0-9.]*|.*|*.|*..*) return 1 ;;
	esac
	echo "$1" | grep -Eq '^[0-9]{1,3}(\.[0-9]{1,3}){3}$'
}

query_ptr() {
	q_ip="$1"
	q_srv="$2"
	if [ -n "$q_srv" ]; then
		nslookup "$q_ip" "$q_srv" 2>/dev/null
	else
		nslookup "$q_ip" 2>/dev/null
	fi | awk -F'= ' '/in-addr\.arpa.*name/{gsub(/\.$/, "", $2); print $2; exit}'
}

clean_host() {
	printf '%s' "$1" | tr -cd 'A-Za-z0-9._-' | cut -c1-63
}

: > "$TMP"
SEEN_IPS=""

for ip in "$@"; do
	is_ipv4 "$ip" || continue
	case " $SEEN_IPS " in
		*" $ip "*) continue ;;
	esac
	SEEN_IPS="$SEEN_IPS $ip"

	h=$(query_ptr "$ip" "$DNS_SRV")
	h=$(clean_host "$h")
	# If primary DNS returned nothing or a generic dashed-IP placeholder, ask gateway too
	if [ -n "$GW_SRV" ] && [ "$GW_SRV" != "$DNS_SRV" ]; then
		if [ -z "$h" ] || echo "$h" | grep -Eq '^[0-9]+-[0-9]+-[0-9]+-[0-9]+\.'; then
			h2=$(clean_host "$(query_ptr "$ip" "$GW_SRV")")
			if [ -n "$h2" ] && ! echo "$h2" | grep -Eq '^[0-9]+-[0-9]+-[0-9]+-[0-9]+\.'; then
				h="$h2"
			fi
		fi
	fi

	[ -n "$h" ] || h="-"
	printf '%s|%s|%s\n' "$ip" "$NOW" "$h" >> "$TMP"
done

# Retain valid unexpired entries for other IPs not in this batch
if [ -f "$CACHE" ]; then
	while IFS='|' read -r cip cts chost; do
		is_ipv4 "$cip" || continue
		case "$cts" in
			""|*[!0-9]*) continue ;;
		esac
		[ $((NOW - cts)) -le "$MAX_CACHE_AGE" ] || continue
		case " $SEEN_IPS " in
			*" $cip "*) continue ;;
		esac
		chost=$(clean_host "$chost")
		[ -n "$chost" ] || chost="-"
		printf '%s|%s|%s\n' "$cip" "$cts" "$chost" >> "$TMP"
	done < "$CACHE"
fi

mv -f "$TMP" "$CACHE"
