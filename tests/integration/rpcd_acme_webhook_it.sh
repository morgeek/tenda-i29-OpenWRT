#!/bin/bash
# Runs ONLY inside a throwaway container with the repository mounted at /src
# (it writes /etc and /tmp as root). Entry point: tests/integration/run_in_docker.sh
# setAcmeConfig must keep the stored webhook URL when the redacted value is submitted back.
P=/src/luci-app-i29-pro/usr/libexec/rpcd/i29pro
mkdir -p /etc/i29acme
printf 'ENABLED=0\nPROVIDER=webhook\nDOMAIN=ap.example.com\nWEBHOOK_URL=https://hooks.example.com/dns/S3CRET?t=1\n' > /etc/i29acme/config
echo '{"enabled":false,"domain":"ap.example.com","provider":"webhook","webhook_url":"https://hooks.example.com/...","renew_days":30,"propagation_sec":20}' \
	| lua5.1 $P call setAcmeConfig
grep -q 'WEBHOOK_URL=https://hooks.example.com/dns/S3CRET?t=1' /etc/i29acme/config \
	&& echo "redacted round-trip keeps secret URL: OK" || { echo "FAIL: stored URL lost"; cat /etc/i29acme/config; exit 1; }
echo '{"enabled":false,"domain":"ap.example.com","provider":"webhook","webhook_url":"https://new.example.org/x","renew_days":30,"propagation_sec":20}' \
	| lua5.1 $P call setAcmeConfig >/dev/null
grep -q 'WEBHOOK_URL=https://new.example.org/x' /etc/i29acme/config && echo "explicit new URL saved: OK" || { echo "FAIL: new URL not saved"; exit 1; }
