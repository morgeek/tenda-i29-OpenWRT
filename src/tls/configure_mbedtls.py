#!/usr/bin/env python3
"""Configure mbedtls 3.6.8 mbedtls_config.h for compact MIPS32-BE TLS 1.3 + 1.2."""

import re
import sys

ENABLE = {
    "MBEDTLS_HAVE_TIME",
    "MBEDTLS_HAVE_TIME_DATE",
    "MBEDTLS_AES_FEWER_TABLES",
    "MBEDTLS_SSL_PROTO_TLS1_2",
    "MBEDTLS_SSL_PROTO_TLS1_3",
    "MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_MODE_EPHEMERAL_ENABLED",
    "MBEDTLS_PSA_CRYPTO_C",
    "MBEDTLS_SSL_CACHE_C",
    "MBEDTLS_SSL_SERVER_NAME_INDICATION",
    "MBEDTLS_SSL_SRV_C",
    "MBEDTLS_SSL_CLI_C",
    "MBEDTLS_ECP_DP_CURVE25519_ENABLED",
    "MBEDTLS_ECP_DP_SECP256R1_ENABLED",
    "MBEDTLS_ECP_DP_SECP384R1_ENABLED",
    "MBEDTLS_CHACHA20_C",
    "MBEDTLS_POLY1305_C",
    "MBEDTLS_CHACHAPOLY_C",
    "MBEDTLS_GCM_C",
    "MBEDTLS_AES_C",
    "MBEDTLS_SHA256_C",
    "MBEDTLS_SHA384_C",
    "MBEDTLS_SHA512_C",
    "MBEDTLS_RSA_C",
    "MBEDTLS_PKCS1_V15",
    "MBEDTLS_PKCS1_V21",
    "MBEDTLS_ECDSA_C",
    "MBEDTLS_ECDH_C",
    "MBEDTLS_X509_CRT_PARSE_C",
    "MBEDTLS_PEM_PARSE_C",
    "MBEDTLS_FS_IO",
}

DISABLE = {
    "MBEDTLS_SSL_PROTO_DTLS",
    "MBEDTLS_SSL_DTLS_ANTI_REPLAY",
    "MBEDTLS_SSL_DTLS_HELLO_VERIFY",
    "MBEDTLS_SSL_DTLS_CLIENT_PORT_REUSE",
    "MBEDTLS_SSL_DTLS_CONNECTION_ID",
    "MBEDTLS_SSL_SESSION_TICKETS",
    "MBEDTLS_SSL_RENEGOTIATION",
    "MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_MODE_PSK_ENABLED",
    "MBEDTLS_SSL_TLS1_3_KEY_EXCHANGE_MODE_PSK_EPHEMERAL_ENABLED",
    "MBEDTLS_CAMELLIA_C",
    "MBEDTLS_ARIA_C",
    "MBEDTLS_DES_C",
    "MBEDTLS_NIST_KW_C",
    "MBEDTLS_RIPEMD160_C",
    "MBEDTLS_MD5_C",
    "MBEDTLS_CIPHER_MODE_CBC",
    "MBEDTLS_CIPHER_MODE_CFB",
    "MBEDTLS_CIPHER_MODE_OFB",
    "MBEDTLS_CIPHER_MODE_XTS",
    "MBEDTLS_SSL_CBC_RECORD_SPLITTING",
    "MBEDTLS_KEY_EXCHANGE_RSA_ENABLED",
    "MBEDTLS_KEY_EXCHANGE_DHE_RSA_ENABLED",
    "MBEDTLS_KEY_EXCHANGE_PSK_ENABLED",
    "MBEDTLS_KEY_EXCHANGE_DHE_PSK_ENABLED",
    "MBEDTLS_KEY_EXCHANGE_RSA_PSK_ENABLED",
    "MBEDTLS_KEY_EXCHANGE_ECDHE_PSK_ENABLED",
    "MBEDTLS_ECP_DP_SECP192R1_ENABLED",
    "MBEDTLS_ECP_DP_SECP224R1_ENABLED",
    "MBEDTLS_ECP_DP_SECP521R1_ENABLED",
    "MBEDTLS_ECP_DP_SECP192K1_ENABLED",
    "MBEDTLS_ECP_DP_SECP224K1_ENABLED",
    "MBEDTLS_ECP_DP_SECP256K1_ENABLED",
    "MBEDTLS_ECP_DP_BP256R1_ENABLED",
    "MBEDTLS_ECP_DP_BP384R1_ENABLED",
    "MBEDTLS_ECP_DP_BP512R1_ENABLED",
    "MBEDTLS_ECP_DP_CURVE448_ENABLED",
    "MBEDTLS_SELF_TEST",
    "MBEDTLS_DEBUG_C",
    "MBEDTLS_X509_CREATE_C",
    "MBEDTLS_X509_CRT_WRITE_C",
    "MBEDTLS_X509_CSR_WRITE_C",
    "MBEDTLS_X509_CSR_PARSE_C",
    "MBEDTLS_PK_WRITE_C",
    "MBEDTLS_PKCS5_C",
    "MBEDTLS_PKCS7_C",
    "MBEDTLS_PKCS12_C",
    "MBEDTLS_CCM_C",
    "MBEDTLS_CMAC_C",
    "MBEDTLS_GCM_LARGE_TABLE",
    "MBEDTLS_AES_ROM_TABLES",
}


def main() -> int:
    if len(sys.argv) != 2:
        sys.exit("usage: configure_mbedtls.py <path/to/mbedtls_config.h>")
    path = sys.argv[1]
    txt = open(path, "r", encoding="utf-8").read()

    out_lines = []
    seen = set()
    pat_en = re.compile(r"^\s*#\s*define\s+(MBEDTLS_[A-Z0-9_]+)\b")
    pat_dis = re.compile(r"^\s*//\s*#\s*define\s+(MBEDTLS_[A-Z0-9_]+)\b")

    for line in txt.splitlines():
        m_en = pat_en.match(line)
        m_dis = pat_dis.match(line)
        if m_en:
            sym = m_en.group(1)
            seen.add(sym)
            if sym in DISABLE:
                out_lines.append(f"//#define {sym}")
                continue
        elif m_dis:
            sym = m_dis.group(1)
            seen.add(sym)
            if sym in ENABLE:
                out_lines.append(f"#define {sym}")
                continue
        out_lines.append(line)

    missing_en = sorted(s for s in ENABLE if s not in seen)
    assert not missing_en, f"Missing expected config symbols in {path}: {missing_en}"

    open(path, "w", encoding="utf-8").write("\n".join(out_lines) + "\n")
    print(f"Configured {path}: enabled={len(ENABLE)} disabled={len(DISABLE)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
