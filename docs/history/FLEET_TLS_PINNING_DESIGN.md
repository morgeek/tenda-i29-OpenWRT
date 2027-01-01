# Fleet TLS Certificate Pinning Design (T14)

> **Archived on 2026-12-25.** Nothing here is a task or a state. **Its decisions 1 to 5 still hold** for whoever changes the fleet or writes `i29-acme` (F7 of [`PLAN.md`](../PLAN.md)).

Status: **approved with the changes below (lead review, 2026-12-14); implemented and verified off-device on 2026-12-15.** Hardware validation on the 4.9 stack was not done and is discontinued by the maintainer's 2026-12-21 decision. See [AGENT_TASKBOARD.md](AGENT_TASKBOARD.md) and [RAM_TRIAL_2026-12-16.md](RAM_TRIAL_2026-12-16.md).

**Verified:**
- With the factory i29 libcurl 7.66 and mbedtls (`tests/integration/peer_pin_stock.py`, on the branch `legacy`):
  the pin is enforced with `VERIFYPEER=0`, for EC and RSA keys. With another key the server receives no request, so
  the token is never sent. This test covers the discontinued 4.9 package stack and is not an active upgrade task.
- On the router VM: the whole chain through rpcd, with the command lines watched during a poll.

**Known limit:** `i29acme` creates a new key at every ACME renewal. A peer with a Let's Encrypt certificate therefore
changes its pin about every two months, and shows a mismatch until the new one is entered (known and accepted: T24, closed 2026-12-16).

**On the 6.12 image** (since T268): `i29acme` 1.2.0 has its own HTTPS client on mbedTLS 3.6 in place of libcurl, and compares the key before it sends the request. Its tests: [`i29acme_tls_it.sh`](../../tests/integration/i29acme_tls_it.sh), which replaces `peer_pin_stock.py` (on `legacy`), and
[`fleet612_it.sh`](../../tests/integration/fleet612_it.sh). The fingerprint and the token are no longer typed: one i29 gives a pairing code with both, for the page of the other.

## Lead review — decisions (supersede the sections below where they differ)

Code at the time of this review, corrected since (`pollFleetPeers` and `manageNeighbors` action `sync_fleet` in the rpcd plugin): `uclient-fetch`/`wget`
with `--no-check-certificate`, and the peer's Bearer token **in argv** (`--header='Authorization: …'`),
readable by any local process through `ps`. Both are fixed by the same change.

1. **Pin the public key, not the certificate:** SHA-256 of the SubjectPublicKeyInfo DER, base64
   (curl's `sha256//<b64>` format). It survives a certificate re-issue that keeps the key (px5g
   self-signed certs are generated once per device).
2. **No TOFU window — out-of-band pin.** Each router shows its own pin in `/pro/` (Admin & Security → HTTPS & Certificates)
   from `i29acme cert-info`, which gains `"spki_sha256":"<b64>"`. The router's Mbed TLS 2.16.3
   [`mbedtls_x509_crt` in 2.16.3](https://github.com/Mbed-TLS/mbedtls/blob/mbedtls-2.16.3/include/mbedtls/x509_crt.h)
   has no `pk_raw` field; the parser stores the complete DER-encoded TBSCertificate in `crt->tbs`
   ([2.16.3 parser](https://github.com/Mbed-TLS/mbedtls/blob/mbedtls-2.16.3/library/x509_crt.c)).
   Extract the encoded SubjectPublicKeyInfo sequence from `crt->tbs` and hash those DER bytes with
   the already-linked `mbedtls_sha256_ret`, so no Mbed TLS symbol is added. Adding a peer requires
   that pin (44-char base64,
   validated); the operator copies it from the peer's screen. Optional convenience: the add dialog
   may show the fingerprint seen on first contact, but it is only saved after the operator
   confirms it matches the peer's screen.
3. **Fetcher: a subcommand of the native binary already linked to `/rom` libcurl 7.66 + mbedtls**,
   not a new binary (flash/overlay budget): `i29acme peer-get <https-url> <sha256//b64-pin>`,
   Bearer token read from **stdin** (never argv/env), `CURLOPT_PINNEDPUBLICKEY` +
   `CURLOPT_SSL_VERIFYPEER=0`/`VERIFYHOST=0` (peers are addressed by RFC1918 IP: the pin *is* the
   identity), HTTPS-only protocols, 4 s timeout, 256 KiB body cap, JSON on stdout. Uses only
   `curl_easy_*` / `curl_slist_*` already in the link stubs; DT_NEEDED unchanged.
4. **Migration:** peers stored without a pin are **not polled**; the Fleet UI marks them "pin
   required" with an "add pin" action. No silent fallback to `--no-check-certificate`, no
   automatic re-pin; a changed key shows "fingerprint mismatch" until the operator enters the new pin.
5. **Same for `sync_fleet`.** Remove every `--no-check-certificate` from the plugin.

**Definition of done (in addition to §2 of the taskboard):** unit test of the pin format validator
and of `spki_sha256` against a fixed certificate (compare with
`openssl x509 -pubkey -noout | openssl pkey -pubin -outform der | openssl dgst -sha256 -binary | base64`);
router-vm scenario: the VM polls its own uhttpd with the right pin (online), a wrong pin (offline,
"mismatch"), and `ps w` during the poll never shows the token. **Must be verified on the VM**:
that libcurl 7.66 + mbedtls enforces `PINNEDPUBLICKEY` with `VERIFYPEER=0`.

---

*Original proposal (by the T14 agent), kept for context:*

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
