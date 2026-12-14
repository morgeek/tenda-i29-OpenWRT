# Fleet TLS Certificate Pinning Design (T14)

Status: design only. No implementation until lead approval.

## Goal

Stop fleet polling from disabling TLS verification while retaining support for uhttpd
certificates that are self-signed or locally issued.

## Trust-on-first-use

1. Add `fingerprint_sha256` to each fleet peer entry in `/etc/i29pro_fleet.json`.
2. On first successful HTTPS connection, pin the DER certificate SHA-256 fingerprint
   and require operator confirmation in the `/pro/` Fleet UI.
3. Store the 32-byte digest as a lowercase hex string with mode `0600`.
4. On subsequent polls, reject a changed fingerprint and surface a revocation/mismatch
   alert. Never update the pin automatically.

## Router capabilities

- `uclient-fetch` supports CA bundle and certificate verification, but local peer
  certificates need a trust store entry or pinning implementation.
- BusyBox `wget` does not provide a simple certificate-fingerprint API.
- The safest implementation is a small native C/uclient TLS helper that verifies
  X.509 and compares SHA-256, or an OpenWrt `curl` build with `CURLOPT_PINNEDPUBLICKEY`.
- Do not place bearer tokens in URLs or process arguments.

## Migration

- Existing peers without a pin remain unverified for one bootstrap window only.
- The polling RPC performs a first-contact handshake and records the candidate
  fingerprint.
- A UI action explicitly activates the pin; until then fleet polling remains
  disabled or the existing connection is warned prominently.
- Replacing a peer certificate requires a UI “Approve new fingerprint” action.

## Security

- Keep the Fleet ACL write-only for polling/configuration.
- Preserve server-side 2FA gating.
- Pinning must be LAN-only and never disable certificate validation silently.
