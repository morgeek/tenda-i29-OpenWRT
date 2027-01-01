/*
 * i29acme — Tiny RFC 8555 ACME v2 DNS-01 Client for Tenda i29 Pro (MIPS32 BE), and the reader of the other i29s (peer-get)
 *
 * Links only against what the image has for its web server: libc and the three libraries of mbedTLS 3.6. Its HTTP is its own
 * (http_answer, https_call below): libcurl would take 250 KB of the flash for the few requests made here.
 *
 * Security properties:
 *   - Fail-closed TLS verification via /etc/ssl/certs/ca-certificates.crt
 *   - API tokens and private keys are NEVER logged or written to /tmp status
 *   - PID lockfile prevents overlapping renewals; DNS TXT cleanup always runs
 *   - Certificate PEM is parsed and verified before updating /etc/uhttpd.{crt,key}
 */

#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#ifndef I29ACME_UNIT_TEST
#include <netdb.h>
#include <poll.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/socket.h>
#define MBEDTLS_ALLOW_PRIVATE_ACCESS	/* the numbers of a P-256 key, for the JWS */
#include <mbedtls/ctr_drbg.h>
#include <mbedtls/ecdsa.h>
#include <mbedtls/ecp.h>
#include <mbedtls/entropy.h>
#include <mbedtls/pk.h>
#include <mbedtls/sha256.h>
#include <mbedtls/ssl.h>
#include <mbedtls/x509_crt.h>
#include <mbedtls/x509_csr.h>
#include <psa/crypto.h>
#endif

#ifndef I29ACME_VERSION
#define I29ACME_VERSION      "1.2.0"
#endif
#define ACME_CA_BUNDLE       "/etc/ssl/certs/ca-certificates.crt"
#define ACME_CFG_DIR         "/etc/i29acme"
#define ACME_CFG_PATH        "/etc/i29acme/config"
#define ACME_ACCT_KEY_PATH   "/etc/i29acme/account.key"
#define ACME_LAST_STAT_PATH  "/etc/i29acme/last_status.json"
#define ACME_TMP_STAT_PATH   "/tmp/i29acme.status"
#define ACME_PID_PATH        "/var/run/i29acme.pid"
#ifndef UHTTPD_CERT_PATH	/* the unit test has its own */
#define UHTTPD_CERT_PATH     "/etc/uhttpd.crt"
#define UHTTPD_KEY_PATH      "/etc/uhttpd.key"
#endif

#define ACME_MAX_SAN         32

#define ACME_PROD_DIR        "https://acme-v02.api.letsencrypt.org/directory"
#define ACME_STAGING_DIR     "https://acme-staging-v02.api.letsencrypt.org/directory"

typedef struct {
	int enabled;
	int staging;
	int renew_days;
	int propagation_sec;
	char domain[256];
	char email[132];
	char provider[24];
	char api_token[512];
	char zone_id[128];
	char webhook_url[256];
	char kid[512];
} acme_cfg_t;

typedef struct {
	int ok;
	int self_signed;
	int days_left;
	char subject[192];
	char issuer[192];
	char not_before[64];
	char not_after[64];
	char san_line[256];
	char san_dns[ACME_MAX_SAN][254];   /* dNSName entries from the parsed certificate */
	int san_count;
	char spki_sha256[53];
	char error[128];
} acme_cert_info_t;

/* -------------------------------------------------------------------------
 * Pure testable helpers (used by both runtime and host ASan/UBSan tests)
 * ------------------------------------------------------------------------- */

static int b64url_encode(const uint8_t *in, size_t len, char *out, size_t out_sz)
{
	static const char tbl[] =
		"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
	size_t i = 0, o = 0;

	if (!out || out_sz == 0)
		return -1;
	while (i < len) {
		size_t rem = len - i;
		uint32_t a = in[i++];
		uint32_t b = (rem > 1) ? in[i++] : 0;
		uint32_t c = (rem > 2) ? in[i++] : 0;
		uint32_t triple = (a << 16) | (b << 8) | c;
		size_t need = (rem == 1) ? 2 : (rem == 2) ? 3 : 4;

		if (o + need >= out_sz) {
			out[0] = '\0';
			return -1;
		}
		out[o++] = tbl[(triple >> 18) & 0x3f];
		out[o++] = tbl[(triple >> 12) & 0x3f];
		if (rem > 1)
			out[o++] = tbl[(triple >> 6) & 0x3f];
		if (rem > 2)
			out[o++] = tbl[triple & 0x3f];
	}
	out[o] = '\0';
	return (int)o;
}

static int acme_base64_encode(const uint8_t *in, size_t len, char *out, size_t out_sz)
{
	static const char tbl[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
	size_t i = 0, o = 0;

	if ((!in && len) || !out || out_sz == 0)
		return -1;
	while (i < len) {
		size_t rem = len - i;
		uint32_t a = in[i++];
		uint32_t b = (rem > 1) ? in[i++] : 0;
		uint32_t c = (rem > 2) ? in[i++] : 0;
		uint32_t triple = (a << 16) | (b << 8) | c;

		if (o + 4 >= out_sz) {
			out[0] = '\0';
			return -1;
		}
		out[o++] = tbl[(triple >> 18) & 0x3f];
		out[o++] = tbl[(triple >> 12) & 0x3f];
		out[o++] = (rem > 1) ? tbl[(triple >> 6) & 0x3f] : '=';
		out[o++] = (rem > 2) ? tbl[triple & 0x3f] : '=';
	}
	out[o] = '\0';
	return (int)o;
}

static int acme_base64_value(unsigned char c)
{
	if (c >= 'A' && c <= 'Z') return c - 'A';
	if (c >= 'a' && c <= 'z') return c - 'a' + 26;
	if (c >= '0' && c <= '9') return c - '0' + 52;
	if (c == '+') return 62;
	if (c == '/') return 63;
	return -1;
}

static int acme_valid_spki_pin(const char *pin)
{
	size_t i;

	if (!pin || strlen(pin) != 52 || memcmp(pin, "sha256//", 8) != 0 || pin[51] != '=')
		return 0;
	for (i = 8; i < 51; i++) {
		if (acme_base64_value((unsigned char)pin[i]) < 0)
			return 0;
	}
	/* 32 bytes produce 43 data characters and one '=', with two zero pad bits. */
	return (acme_base64_value((unsigned char)pin[50]) & 0x03) == 0;
}

static int acme_der_read_tlv(const uint8_t **cursor, const uint8_t *end,
			     uint8_t expected_tag, const uint8_t **der, size_t *der_len)
{
	const uint8_t *p;
	size_t len = 0, n, i;
	uint8_t first;

	if (!cursor || !*cursor || !end || *cursor >= end)
		return -1;
	p = *cursor;
	if (*p++ != expected_tag || p >= end)
		return -1;
	first = *p++;
	if ((first & 0x80) == 0) {
		len = first;
	} else {
		n = first & 0x7f;
		if (n == 0 || n > sizeof(size_t) || (size_t)(end - p) < n || p[0] == 0)
			return -1;
		for (i = 0; i < n; i++) {
			if (len > (SIZE_MAX >> 8))
				return -1;
			len = (len << 8) | p[i];
		}
		p += n;
		if (len < 128)
			return -1;
	}
	if (len > (size_t)(end - p))
		return -1;
	if (der)
		*der = *cursor;
	if (der_len)
		*der_len = (size_t)(p - *cursor) + len;
	*cursor = p + len;
	return 0;
}

static int acme_extract_spki_der(const uint8_t *tbs, size_t tbs_len,
				 const uint8_t **spki, size_t *spki_len)
{
	const uint8_t *p, *end, *outer, *spki_start;
	size_t outer_len, len;
	uint8_t next_tag;
	int i;
	static const uint8_t sequence_tags[] = { 0x30, 0x30, 0x30, 0x30 };

	if (!tbs || !tbs_len || !spki || !spki_len)
		return -1;
	p = tbs;
	end = tbs + tbs_len;
	if (acme_der_read_tlv(&p, end, 0x30, &outer, &outer_len) != 0 || p != end)
		return -1;
	p = outer + 1;
	/* Advance over the outer SEQUENCE length octets. */
	{
		size_t header_len = outer_len;
		const uint8_t *q = outer + 1;
		uint8_t first = *q++;
		if (first & 0x80)
			q += (first & 0x7f);
		if ((size_t)(q - outer) >= header_len)
			return -1;
		p = q;
		end = outer + header_len;
	}
	if (p >= end)
		return -1;
	if (*p == 0xa0 && acme_der_read_tlv(&p, end, 0xa0, NULL, NULL) != 0)
		return -1;
	if (acme_der_read_tlv(&p, end, 0x02, NULL, NULL) != 0)
		return -1;
	for (i = 0; i < 4; i++) {
		if (acme_der_read_tlv(&p, end, sequence_tags[i], NULL, NULL) != 0)
			return -1;
	}
	if (p >= end)
		return -1;
	next_tag = *p;
	if (next_tag != 0x30)
		return -1;
	spki_start = p;
	if (acme_der_read_tlv(&p, end, 0x30, NULL, &len) != 0)
		return -1;
	*spki = spki_start;
	*spki_len = len;
	return 0;
}

static int acme_valid_rfc1918_ipv4(const char *ip)
{
	unsigned int octet[4] = { 0, 0, 0, 0 };
	int part = 0, digits = 0;
	const unsigned char *p = (const unsigned char *)ip;

	if (!ip || !*ip)
		return 0;
	for (;;) {
		if (*p >= '0' && *p <= '9') {
			if (digits == 0 && *p == '0' && p[1] >= '0' && p[1] <= '9')
				return 0;
			if (++digits > 3)
				return 0;
			octet[part] = octet[part] * 10 + (*p++ - '0');
			if (octet[part] > 255)
				return 0;
		} else if (*p == '.' && digits > 0 && part < 3) {
			part++;
			digits = 0;
			p++;
		} else if (*p == '\0' && digits > 0 && part == 3) {
			break;
		} else {
			return 0;
		}
	}
	return octet[0] == 10 ||
	       (octet[0] == 172 && octet[1] >= 16 && octet[1] <= 31) ||
	       (octet[0] == 192 && octet[1] == 168);
}

static int acme_valid_peer_url(const char *url)
{
	const char *host, *port, *path;
	char ip[16];
	unsigned long port_num = 0;
	size_t ip_len;

	if (!url || strlen(url) > 80 || strncmp(url, "https://", 8) != 0)
		return 0;
	host = url + 8;
	port = strchr(host, ':');
	path = strchr(host, '/');
	if (!port || !path || port > path || strcmp(path, "/cgi-bin/status.json") != 0)
		return 0;
	ip_len = (size_t)(port - host);
	if (ip_len == 0 || ip_len >= sizeof(ip) || memchr(port + 1, ':', (size_t)(path - port - 1)))
		return 0;
	memcpy(ip, host, ip_len);
	ip[ip_len] = '\0';
	if (!acme_valid_rfc1918_ipv4(ip) || port + 1 == path)
		return 0;
	{
		const char *p;
		for (p = port + 1; p < path; p++) {
			if (*p < '0' || *p > '9')
				return 0;
			port_num = port_num * 10 + (unsigned long)(*p - '0');
			if (port_num > 65535)
				return 0;
		}
	}
	return port_num > 0;
}

static size_t json_escape(const char *in, char *out, size_t out_sz)
{
	size_t o = 0;
	const unsigned char *p = (const unsigned char *)(in ? in : "");

	if (!out || out_sz == 0)
		return 0;
	while (*p && o + 7 < out_sz) {
		unsigned char c = *p++;
		if (c == '"' || c == '\\') {
			out[o++] = '\\';
			out[o++] = (char)c;
		} else if (c == '\n') {
			out[o++] = '\\';
			out[o++] = 'n';
		} else if (c == '\r') {
			out[o++] = '\\';
			out[o++] = 'r';
		} else if (c == '\t') {
			out[o++] = '\\';
			out[o++] = 't';
		} else if (c < 0x20) {
			/* drop control chars cleanly */
		} else {
			out[o++] = (char)c;
		}
	}
	out[o] = '\0';
	return o;
}

static const char *skip_ws(const char *p)
{
	while (p && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n'))
		p++;
	return p;
}

static const char *skip_json_string(const char *p)
{
	if (!p || *p != '"')
		return NULL;
	p++;
	while (*p) {
		if (*p == '\\') {
			if (!p[1])
				return NULL;
			p += 2;
			continue;
		}
		if (*p == '"')
			return p + 1;
		p++;
	}
	return NULL;
}

static const char *read_json_str_at(const char *p, char *out, size_t out_sz)
{
	size_t o = 0;

	if (!p || *p != '"' || !out || out_sz == 0)
		return NULL;
	p++;
	while (*p && *p != '"') {
		unsigned char c = (unsigned char)*p++;
		if (c == '\\' && *p) {
			unsigned char esc = (unsigned char)*p++;
			if (esc == 'n')
				c = '\n';
			else if (esc == 'r')
				c = '\r';
			else if (esc == 't')
				c = '\t';
			else
				c = esc;
		}
		if (o + 1 < out_sz)
			out[o++] = (char)c;
	}
	if (*p != '"') {
		out[0] = '\0';
		return NULL;
	}
	out[o] = '\0';
	return p + 1;
}

static const char *find_json_key_value(const char *json, const char *key)
{
	size_t klen;
	const char *p;
	int depth = 1;

	if (!json || !key || !*key)
		return NULL;
	p = skip_ws(json);
	if (!p || *p != '{')
		return NULL;
	p++;
	klen = strlen(key);
	while (*p && depth > 0) {
		if (*p == '"') {
			const char *end = skip_json_string(p);
			if (!end)
				return NULL;
			if (depth == 1 && (size_t)(end - p - 2) == klen &&
			    memcmp(p + 1, key, klen) == 0) {
				const char *q = skip_ws(end);
				if (*q == ':')
					return skip_ws(q + 1);
			}
			p = end;
			continue;
		}
		if (*p == '{' || *p == '[')
			depth++;
		else if (*p == '}' || *p == ']')
			depth--;
		p++;
	}
	return NULL;
}

static int json_find_string(const char *json, const char *key, char *out, size_t out_sz)
{
	const char *v;

	if (!out || out_sz == 0)
		return 0;
	out[0] = '\0';
	v = find_json_key_value(json, key);
	if (!v || *v != '"')
		return 0;
	return read_json_str_at(v, out, out_sz) != NULL;
}

/*
 * Like json_find_string() but at any nesting depth (first match in document order,
 * strings skipped correctly). Only for diagnostics such as an authorization's
 * challenges[].error.detail; protocol decisions ("status", URLs) use the top level.
 */
static int json_find_string_any(const char *json, const char *key, char *out, size_t out_sz)
{
	size_t klen;
	const char *p = json;

	if (!out || out_sz == 0)
		return 0;
	out[0] = '\0';
	if (!json || !key || !*key)
		return 0;
	klen = strlen(key);
	while (p && *p) {
		if (*p == '"') {
			const char *end = skip_json_string(p);
			if (!end)
				return 0;
			if ((size_t)(end - p - 2) == klen && memcmp(p + 1, key, klen) == 0) {
				const char *q = skip_ws(end);
				if (*q == ':') {
					q = skip_ws(q + 1);
					if (*q == '"')
						return read_json_str_at(q, out, out_sz) != NULL;
				}
			}
			p = end;
			continue;
		}
		p++;
	}
	return 0;
}

/* String `key` inside the top-level object member `obj` ({"obj":{"key":"..."}}). */
static int json_find_nested_string(const char *json, const char *obj, const char *key,
                                   char *out, size_t out_sz)
{
	const char *v;

	if (!out || out_sz == 0)
		return 0;
	out[0] = '\0';
	v = find_json_key_value(json, obj);
	if (!v || *v != '{')
		return 0;
	return json_find_string(v, key, out, out_sz);
}

static int json_find_first_array_str(const char *json, const char *key, char *out, size_t out_sz)
{
	const char *v;

	if (!out || out_sz == 0)
		return 0;
	out[0] = '\0';
	v = find_json_key_value(json, key);
	if (!v || *v != '[')
		return 0;
	v = skip_ws(v + 1);
	if (*v != '"')
		return 0;
	return read_json_str_at(v, out, out_sz) != NULL;
}

static int json_find_dns01_challenge(const char *json, char *url_out, size_t url_sz, char *tok_out, size_t tok_sz)
{
	const char *arr;
	const char *p;

	if (!url_out || !tok_out || url_sz == 0 || tok_sz == 0)
		return 0;
	url_out[0] = '\0';
	tok_out[0] = '\0';
	arr = find_json_key_value(json, "challenges");
	if (!arr || *arr != '[')
		return 0;

	p = skip_ws(arr + 1);
	while (*p && *p != ']') {
		if (*p == '{') {
			const char *obj_start = p;
			int depth = 0, in_q = 0;
			while (*p) {
				if (*p == '\\' && in_q) {
					p += p[1] ? 2 : 1;
					continue;
				}
				if (*p == '"') {
					in_q = !in_q;
				} else if (!in_q) {
					if (*p == '{')
						depth++;
					else if (*p == '}') {
						depth--;
						if (depth == 0) {
							size_t olen = (size_t)(p - obj_start + 1);
							char *obj = (char *)malloc(olen + 1);
							if (obj) {
								char ctype[32];
								memcpy(obj, obj_start, olen);
								obj[olen] = '\0';
								if (json_find_string(obj, "type", ctype, sizeof(ctype)) &&
								    strcmp(ctype, "dns-01") == 0) {
									int has_u = json_find_string(obj, "url", url_out, url_sz);
									int has_t = json_find_string(obj, "token", tok_out, tok_sz);
									free(obj);
									return (has_u && has_t && url_out[0] && tok_out[0]);
								}
								free(obj);
							}
							p++;
							break;
						}
					}
				}
				p++;
			}
		} else {
			p++;
		}
	}
	return 0;
}

static int acme_valid_domain(const char *d)
{
	size_t len, i, labels = 0, lab_len = 0;
	const char *s = d;

	if (!d)
		return 0;
	if (d[0] == '*' && d[1] == '.')
		s = d + 2;
	len = strlen(s);
	/* <= 200 incl. "*.": acme_build_san_ext() encodes lengths in the 1-byte 0x81 form,
	 * which overflows for names close to the 253-char DNS maximum. */
	if (len < 3 || strlen(d) > 200)
		return 0;
	for (i = 0; i < len; i++) {
		unsigned char c = (unsigned char)s[i];
		if (c == '.') {
			if (lab_len == 0 || lab_len > 63 || s[i - 1] == '-')
				return 0;
			labels++;
			lab_len = 0;
		} else if (isalnum(c) || c == '-') {
			if (lab_len == 0 && c == '-')
				return 0;
			lab_len++;
		} else {
			return 0;
		}
	}
	if (lab_len == 0 || lab_len > 63 || s[len - 1] == '-' || labels < 1)
		return 0;
	return 1;
}

static int acme_valid_email(const char *e)
{
	size_t len, i;
	const char *at;

	if (!e || !*e)
		return 1; /* optional */
	len = strlen(e);
	if (len < 5 || len > 128)
		return 0;
	at = strchr(e, '@');
	if (!at || at == e || strchr(at + 1, '@'))
		return 0;
	for (i = 0; i < len; i++) {
		unsigned char c = (unsigned char)e[i];
		if (isalnum(c) || c == '.' || c == '_' || c == '-' || c == '+' || c == '@')
			continue;
		return 0;
	}
	return acme_valid_domain(at + 1);
}

static int acme_valid_provider(const char *p)
{
	if (!p)
		return 0;
	return (strcmp(p, "cloudflare") == 0 ||
	        strcmp(p, "duckdns") == 0 ||
	        strcmp(p, "desec") == 0 ||
	        strcmp(p, "webhook") == 0);
}

static void copy_str(char *dst, size_t dst_sz, const char *src)
{
	size_t n;

	if (!dst || dst_sz == 0)
		return;
	if (!src) {
		dst[0] = '\0';
		return;
	}
	n = strlen(src);
	if (n >= dst_sz)
		n = dst_sz - 1;
	memcpy(dst, src, n);
	dst[n] = '\0';
}

static void acme_base_domain(const char *domain, char *out, size_t out_sz)
{
	if (!out || out_sz == 0)
		return;
	out[0] = '\0';
	if (!domain)
		return;
	if (domain[0] == '*' && domain[1] == '.')
		domain += 2;
	copy_str(out, out_sz, domain);
}

static size_t acme_build_san_ext(const char *domain, uint8_t *der, size_t der_sz)
{
	size_t dlen;
	size_t inner_hdr, outer_hdr, total;
	size_t idx = 0;

	if (!domain || !*domain || !der)
		return 0;
	dlen = strlen(domain);
	if (dlen > 253)
		return 0;
	inner_hdr = (dlen < 128) ? 2 : 3;
	outer_hdr = ((dlen + inner_hdr) < 128) ? 2 : 3;
	total = outer_hdr + inner_hdr + dlen;
	if (total > der_sz)
		return 0;

	der[idx++] = 0x30; /* SEQUENCE */
	if (outer_hdr == 2) {
		der[idx++] = (uint8_t)(inner_hdr + dlen);
	} else {
		der[idx++] = 0x81;
		der[idx++] = (uint8_t)(inner_hdr + dlen);
	}
	der[idx++] = 0x82; /* context-specific [2] dNSName IA5String */
	if (inner_hdr == 2) {
		der[idx++] = (uint8_t)dlen;
	} else {
		der[idx++] = 0x81;
		der[idx++] = (uint8_t)dlen;
	}
	memcpy(der + idx, domain, dlen);
	idx += dlen;
	return idx;
}

static int ci_strncasecmp(const char *a, const char *b, size_t n)
{
	for (size_t i = 0; i < n; i++) {
		unsigned char ca = (unsigned char)tolower((unsigned char)a[i]);
		unsigned char cb = (unsigned char)tolower((unsigned char)b[i]);
		if (ca != cb)
			return (int)ca - (int)cb;
		if (ca == 0)
			return 0;
	}
	return 0;
}

static int acme_parse_header(const char *headers, const char *name, char *out, size_t out_sz)
{
	size_t nlen;
	const char *line = headers;

	if (!headers || !name || !out || out_sz == 0)
		return 0;
	out[0] = '\0';
	nlen = strlen(name);
	while (line && *line) {
		const char *eol = strpbrk(line, "\r\n");
		size_t llen = eol ? (size_t)(eol - line) : strlen(line);
		if (llen > nlen + 1 &&
		    ci_strncasecmp(line, name, nlen) == 0 &&
		    line[nlen] == ':') {
			const char *val = line + nlen + 1;
			size_t vlen;
			while ((size_t)(val - line) < llen && (*val == ' ' || *val == '\t'))
				val++;
			vlen = llen - (size_t)(val - line);
			while (vlen > 0 && (val[vlen - 1] == ' ' || val[vlen - 1] == '\t'))
				vlen--;
			if (vlen >= out_sz)
				vlen = out_sz - 1;
			memcpy(out, val, vlen);
			out[vlen] = '\0';
			return vlen > 0;
		}
		if (!eol)
			break;
		line = eol;
		while (*line == '\r' || *line == '\n')
			line++;
	}
	return 0;
}

/* ---- HTTP/1.1 over TLS: the part without a network, which the unit test and the fuzzer read ---- */

/*
 * https://HOST[:PORT][/PATH][?QUERY]. Anything else is refused: another scheme, a name and password, an IPv6 address, a space or a
 * control character (it would put a line of its own in the request). `path` points into `url`, up to `path_len` ("" for none).
 */
static int http_split_url(const char *url, char *host, size_t host_sz, char port[6], const char **path, size_t *path_len)
{
	const char *p, *h;
	size_t n;
	unsigned long v = 0;

	if (!url || strncmp(url, "https://", 8) != 0 || strlen(url) > 2048)
		return 0;
	for (p = url; *p; p++) {
		if ((unsigned char)*p <= 0x20 || (unsigned char)*p >= 0x7f)
			return 0;
	}
	h = url + 8;
	n = strspn(h, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-");
	if (n == 0 || n >= host_sz || h[0] == '.' || h[0] == '-')
		return 0;
	memcpy(host, h, n);
	host[n] = '\0';
	p = h + n;
	strcpy(port, "443");
	if (*p == ':') {
		size_t digits = strspn(++p, "0123456789");

		if (digits == 0 || digits > 5)
			return 0;
		memcpy(port, p, digits);
		port[digits] = '\0';
		v = strtoul(port, NULL, 10);
		if (v == 0 || v > 65535)
			return 0;
		p += digits;
	}
	if (*p && *p != '/' && *p != '?' && *p != '#')
		return 0;
	*path = p;
	*path_len = strcspn(p, "#");
	return 1;
}

typedef struct {
	int code;		/* 200 */
	size_t head;		/* where its header starts in the buffer, and the length of its lines, without the empty one */
	size_t head_len;
	size_t body;		/* where the body starts in the buffer, and its length */
	size_t body_len;
	int too_large;
} http_answer_t;

/* One header field that may come once. 0 = not there, 1 = in `out`, -1 = twice, or too long */
static int http_field(const char *head, size_t len, const char *name, char *out, size_t out_sz)
{
	size_t nlen = strlen(name);
	int found = 0;

	while (len > 0) {
		const char *nl = memchr(head, '\n', len);
		size_t ll = nl ? (size_t)(nl - head) + 1 : len, n = ll;

		while (n > 0 && (head[n - 1] == '\n' || head[n - 1] == '\r' || head[n - 1] == ' ' || head[n - 1] == '\t'))
			n--;
		if (n > nlen && head[nlen] == ':' && ci_strncasecmp(head, name, nlen) == 0) {
			size_t i = nlen + 1;

			while (i < n && (head[i] == ' ' || head[i] == '\t'))
				i++;
			if (found || n - i >= out_sz)
				return -1;
			memcpy(out, head + i, n - i);
			out[n - i] = '\0';
			found = 1;
		}
		head += ll;
		len -= ll;
	}
	return found;
}

/* The chunks of a body, from `p`. 1 = whole: they are joined at the place of the first one, `out_len` bytes. 0 = more is to come */
static int http_chunks(char *p, size_t len, size_t max, size_t *out_len, int *too_large)
{
	int pass;

	for (pass = 0; pass < 2; pass++) {	/* first look, then move: a part of an answer is left as it is */
		size_t i = 0, total = 0;

		for (;;) {
			size_t size = 0, digits = 0;

			for (; i < len && isxdigit((unsigned char)p[i]); i++, digits++) {
				int c = tolower((unsigned char)p[i]);

				if (digits >= 7)
					return -1;
				size = size * 16 + (size_t)(c <= '9' ? c - '0' : c - 'a' + 10);
			}
			if (i >= len)
				return 0;
			if (digits == 0)
				return -1;
			while (i < len && p[i] != '\n') {	/* an extension of the chunk: nobody reads it */
				if (++i > len || digits++ > 200)
					return -1;
			}
			if (i >= len)
				return 0;
			i++;
			if (size == 0)
				break;
			if (size > max - total) {
				*too_large = 1;
				return -1;
			}
			if (len - i < size + 2)
				return 0;
			if (p[i + size] != '\r' || p[i + size + 1] != '\n')
				return -1;
			if (pass == 1)
				memmove(p + total, p + i, size);
			total += size;
			i += size + 2;
		}
		*out_len = total;	/* what may follow the last chunk is left out: the connection closes */
	}
	return 1;
}

/*
 * What has come so far of an answer, `len` bytes in `buf` (and one more, free). 1 = it is whole, 0 = more is to come, -1 = it is no
 * answer that we take. `closed`: the other end has said, under TLS, that nothing follows; it is the only end of a body without length.
 */
static int http_answer(char *buf, size_t len, int closed, int no_body, size_t max, http_answer_t *a)
{
	size_t start = 0;
	char v[32];
	int r;

	memset(a, 0, sizeof(*a));
	for (;;) {	/* the answers 1xx come before the real one */
		const char *end = NULL;
		size_t i;

		for (i = start; i + 3 < len; i++) {
			if (buf[i] == '\r' && memcmp(buf + i, "\r\n\r\n", 4) == 0) {
				end = buf + i;
				break;
			}
		}
		if (!end)
			return closed || len - start > 32768 ? -1 : 0;
		if (end - (buf + start) < 12 || memcmp(buf + start, "HTTP/1.", 7) != 0 || buf[start + 8] != ' ' ||
		    !isdigit((unsigned char)buf[start + 9]) || !isdigit((unsigned char)buf[start + 10]) ||
		    !isdigit((unsigned char)buf[start + 11]))
			return -1;
		a->code = (buf[start + 9] - '0') * 100 + (buf[start + 10] - '0') * 10 + (buf[start + 11] - '0');
		a->head = start;
		a->head_len = (size_t)(end - buf) + 2 - start;
		a->body = (size_t)(end - buf) + 4;
		if (a->code >= 200)
			break;
		if (a->code < 100 || a->code == 101)
			return -1;
		start = a->body;
	}
	if (memchr(buf + start, '\0', a->head_len))
		return -1;
	if (no_body || a->code == 204 || a->code == 304)
		return 1;
	r = http_field(buf + start, a->head_len, "Transfer-Encoding", v, sizeof(v));
	if (r != 0) {
		if (r < 0 || strcasecmp(v, "chunked") != 0)
			return -1;
		r = http_chunks(buf + a->body, len - a->body, max, &a->body_len, &a->too_large);
		return r == 0 && closed ? -1 : r;
	}
	r = http_field(buf + start, a->head_len, "Content-Length", v, sizeof(v));
	if (r != 0) {
		size_t digits = strspn(v, "0123456789"), want;

		if (r < 0 || digits == 0 || digits > 9 || v[digits])
			return -1;
		want = strtoul(v, NULL, 10);
		if (want > max) {
			a->too_large = 1;
			return -1;
		}
		if (len - a->body < want)
			return closed ? -1 : 0;
		a->body_len = want;
		return 1;
	}
	a->body_len = len - a->body;
	if (a->body_len > max) {
		a->too_large = 1;
		return -1;
	}
	return closed ? 1 : 0;
}

/* Howard Hinnant civil-from-days / days-from-civil (1970-01-01 == 0), timegm-free */
static int64_t days_from_civil(int y, int m, int d)
{
	y -= (m <= 2);
	int64_t era = (y >= 0 ? y : y - 399) / 400;
	unsigned yoe = (unsigned)(y - era * 400);
	unsigned doy = (153 * (unsigned)(m + (m > 2 ? -3 : 9)) + 2) / 5 + (unsigned)d - 1;
	unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
	return era * 146097 + (int64_t)doe - 719468;
}

static int acme_days_until(int year, int mon, int day, int hour, int min, int sec, time_t now_utc)
{
	int64_t days = days_from_civil(year, mon, day);
	int64_t target = days * 86400LL + hour * 3600LL + min * 60LL + sec;
	int64_t diff = target - (int64_t)now_utc;
	if (diff >= 0)
		return (int)(diff / 86400LL);
	return (int)((diff - 86399LL) / 86400LL);
}

static void acme_cfg_init(acme_cfg_t *cfg)
{
	memset(cfg, 0, sizeof(*cfg));
	cfg->renew_days = 30;
	cfg->propagation_sec = 20;
}

static void acme_parse_config_line(const char *line, acme_cfg_t *cfg)
{
	const char *eq;
	char key[64];
	char val[512];
	size_t klen, vlen;

	if (!line || !cfg)
		return;
	while (*line == ' ' || *line == '\t')
		line++;
	if (*line == '#' || *line == '\0' || *line == '\r' || *line == '\n')
		return;
	eq = strchr(line, '=');
	if (!eq || eq == line)
		return;
	klen = (size_t)(eq - line);
	while (klen > 0 && (line[klen - 1] == ' ' || line[klen - 1] == '\t'))
		klen--;
	if (klen >= sizeof(key))
		return;
	memcpy(key, line, klen);
	key[klen] = '\0';

	eq++;
	while (*eq == ' ' || *eq == '\t')
		eq++;
	vlen = strcspn(eq, "\r\n");
	if (vlen >= 2 && ((eq[0] == '\'' && eq[vlen - 1] == '\'') || (eq[0] == '"' && eq[vlen - 1] == '"'))) {
		eq++;
		vlen -= 2;
	}
	if (vlen >= sizeof(val))
		vlen = sizeof(val) - 1;
	memcpy(val, eq, vlen);
	val[vlen] = '\0';

	if (strcmp(key, "ENABLED") == 0) {
		cfg->enabled = (strcmp(val, "1") == 0 || strcmp(val, "true") == 0);
	} else if (strcmp(key, "STAGING") == 0) {
		cfg->staging = (strcmp(val, "1") == 0 || strcmp(val, "true") == 0);
	} else if (strcmp(key, "RENEW_DAYS") == 0) {
		int d = atoi(val);
		if (d >= 1 && d <= 85)
			cfg->renew_days = d;
	} else if (strcmp(key, "PROPAGATION_SEC") == 0) {
		int s = atoi(val);
		if (s >= 5 && s <= 300)
			cfg->propagation_sec = s;
	} else if (strcmp(key, "DOMAIN") == 0) {
		copy_str(cfg->domain, sizeof(cfg->domain), val);
	} else if (strcmp(key, "EMAIL") == 0) {
		copy_str(cfg->email, sizeof(cfg->email), val);
	} else if (strcmp(key, "PROVIDER") == 0) {
		copy_str(cfg->provider, sizeof(cfg->provider), val);
	} else if (strcmp(key, "API_TOKEN") == 0) {
		copy_str(cfg->api_token, sizeof(cfg->api_token), val);
	} else if (strcmp(key, "ZONE_ID") == 0) {
		copy_str(cfg->zone_id, sizeof(cfg->zone_id), val);
	} else if (strcmp(key, "WEBHOOK_URL") == 0) {
		copy_str(cfg->webhook_url, sizeof(cfg->webhook_url), val);
	} else if (strcmp(key, "KID") == 0) {
		copy_str(cfg->kid, sizeof(cfg->kid), val);
	}
}

static int acme_build_jwk(const char *x_b64, const char *y_b64, char *out, size_t out_sz)
{
	int n;

	if (!x_b64 || !y_b64 || !*x_b64 || !*y_b64 || !out || out_sz == 0)
		return -1;
	/* RFC 7638 canonical lexicographic order: crv, kty, x, y — zero whitespace */
	n = snprintf(out, out_sz,
	             "{\"crv\":\"P-256\",\"kty\":\"EC\",\"x\":\"%s\",\"y\":\"%s\"}",
	             x_b64, y_b64);
	if (n < 0 || (size_t)n >= out_sz)
		return -1;
	return n;
}

static int parse_x509_crt_info_text(const char *info, time_t now_utc, acme_cert_info_t *ci)
{
	const char *p = info;
	int nb_y = 0, nb_m = 0, nb_d = 0, nb_H = 0, nb_M = 0, nb_S = 0;
	int na_y = 0, na_m = 0, na_d = 0, na_H = 0, na_M = 0, na_S = 0;
	int have_after = 0;

	memset(ci, 0, sizeof(*ci));
	if (!info || !*info) {
		snprintf(ci->error, sizeof(ci->error), "Empty certificate metadata");
		return 0;
	}
	while (*p) {
		const char *eol = strchr(p, '\n');
		size_t llen = eol ? (size_t)(eol - p) : strlen(p);
		char line[512];
		if (llen >= sizeof(line))
			llen = sizeof(line) - 1;
		memcpy(line, p, llen);
		line[llen] = '\0';

		const char *colon = strchr(line, ':');
		if (colon) {
			const char *val = colon + 1;
			while (*val == ' ' || *val == '\t')
				val++;
			if (strncmp(line, "issuer name", 11) == 0) {
				copy_str(ci->issuer, sizeof(ci->issuer), val);
			} else if (strncmp(line, "subject name", 12) == 0) {
				copy_str(ci->subject, sizeof(ci->subject), val);
			} else if (strncmp(line, "subject alt name", 16) == 0) {
				copy_str(ci->san_line, sizeof(ci->san_line), val);
			} else if (strncmp(line, "issued  on", 10) == 0 || strncmp(line, "issued on", 9) == 0) {
				if (sscanf(val, "%d-%d-%d %d:%d:%d", &nb_y, &nb_m, &nb_d, &nb_H, &nb_M, &nb_S) == 6 &&
				    nb_y >= 1970 && nb_y <= 9999 && nb_m >= 1 && nb_m <= 12 && nb_d >= 1 && nb_d <= 31 &&
				    nb_H >= 0 && nb_H <= 23 && nb_M >= 0 && nb_M <= 59 && nb_S >= 0 && nb_S <= 60) {
					snprintf(ci->not_before, sizeof(ci->not_before),
					         "%04d-%02d-%02d %02d:%02d:%02d", nb_y, nb_m, nb_d, nb_H, nb_M, nb_S);
				}
			} else if (strncmp(line, "expires on", 10) == 0) {
				if (sscanf(val, "%d-%d-%d %d:%d:%d", &na_y, &na_m, &na_d, &na_H, &na_M, &na_S) == 6 &&
				    na_y >= 1970 && na_y <= 9999 && na_m >= 1 && na_m <= 12 && na_d >= 1 && na_d <= 31 &&
				    na_H >= 0 && na_H <= 23 && na_M >= 0 && na_M <= 59 && na_S >= 0 && na_S <= 60) {
					snprintf(ci->not_after, sizeof(ci->not_after),
					         "%04d-%02d-%02d %02d:%02d:%02d", na_y, na_m, na_d, na_H, na_M, na_S);
					ci->days_left = acme_days_until(na_y, na_m, na_d, na_H, na_M, na_S, now_utc);
					have_after = 1;
				}
			}
		}
		if (!eol)
			break;
		p = eol + 1;
	}
	if (!have_after) {
		snprintf(ci->error, sizeof(ci->error), "Missing expiration date");
		return 0;
	}
	ci->self_signed = (ci->subject[0] && ci->issuer[0] && strcmp(ci->subject, ci->issuer) == 0) ? 1 : 0;
	ci->ok = 1;
	return 1;
}

/* Record one dNSName (raw IA5String bytes) taken from the parsed certificate. */
static int acme_cert_add_san(acme_cert_info_t *ci, const unsigned char *p, size_t len)
{
	size_t i;

	if (!ci || !p || len == 0 || len >= sizeof(ci->san_dns[0]) || ci->san_count >= ACME_MAX_SAN)
		return 0;
	for (i = 0; i < len; i++) {
		if (p[i] <= 0x20 || p[i] >= 0x7f)
			return 0;
	}
	memcpy(ci->san_dns[ci->san_count], p, len);
	ci->san_dns[ci->san_count][len] = '\0';
	ci->san_count++;
	return 1;
}

/* Extract the CN value from an mbedtls DN string such as "C=FR, O=x, CN=name". */
static int acme_csr_subject(const char *base_dom, char *subject, size_t subject_sz)
{
	size_t len;

	if (!base_dom || !subject || subject_sz == 0)
		return 0;
	len = strlen(base_dom);
	if (len == 0)
		return 0;
	if (len <= 64) {
		if (snprintf(subject, subject_sz, "CN=%s", base_dom) >= (int)subject_sz)
			return 0;
	} else {
		subject[0] = '\0';
	}
	return 1;
}

static int acme_subject_cn(const char *subject, char *out, size_t out_sz)
{
	const char *p = subject;

	while (p && *p) {
		if (strncmp(p, "CN=", 3) == 0) {
			const char *v = p + 3;
			size_t n = strcspn(v, ",");
			if (n == 0 || n >= out_sz)
				return 0;
			memcpy(out, v, n);
			out[n] = '\0';
			return 1;
		}
		p = strstr(p, ", ");
		if (p)
			p += 2;
	}
	return 0;
}

/*
 * Is the installed certificate the one issued for `domain`? The CSR carries exactly
 * one dNSName SAN equal to the configured domain (wildcards included), so require an
 * exact case-insensitive SAN match. Per RFC 6125 the CN is only consulted when the
 * certificate has no dNSName SAN at all (CAs are dropping the CN altogether).
 */
static int cloudflare_find_record_id(const char *json, const char *txt_val,
                                     char *id_out, size_t id_sz)
{
	const char *p = json;
	char id[128], content[256];

	if (!json || !txt_val || !id_out || id_sz == 0)
		return 0;
	id_out[0] = '\0';
	while ((p = strstr(p, "\"id\":\"")) != NULL) {
		const char *obj_start = p;
		const char *obj_end;
		char obj[2048];
		size_t olen;

		while (obj_start > json && *obj_start != '{')
			obj_start--;
		obj_end = strchr(p, '}');
		if (!obj_end)
			break;
		olen = (size_t)(obj_end - obj_start + 1);
		if (olen >= sizeof(obj))
			break;
		memcpy(obj, obj_start, olen);
		obj[olen] = '\0';
		if (json_find_string(obj, "id", id, sizeof(id)) &&
		    json_find_string(obj, "content", content, sizeof(content)) &&
		    strstr(content, txt_val) != NULL) {
			copy_str(id_out, id_sz, id);
			return 1;
		}
		p++;
	}
	return 0;
}

static int desec_split_zone(const char *qname, const char *zones_json,
                            char *zone_out, size_t zone_sz,
                            char *subname_out, size_t subname_sz)
{
	const char *p = zones_json;
	size_t best = 0;
	char zone[256];

	if (!qname || !zones_json || !zone_out || !subname_out)
		return 0;
	zone_out[0] = '\0';
	subname_out[0] = '\0';
	while ((p = strstr(p, "\"name\":\"")) != NULL) {
		const char *v = p + 8;
		const char *end = strchr(v, '"');
		size_t n;
		if (!end)
			break;
		n = (size_t)(end - v);
		if (n == 0 || n >= sizeof(zone)) {
			p = end;
			continue;
		}
		memcpy(zone, v, n);
		zone[n] = '\0';
		if (n > best && strlen(qname) >= n &&
		    strcasecmp(qname + strlen(qname) - n, zone) == 0 &&
		    (strlen(qname) == n || qname[strlen(qname) - n - 1] == '.')) {
			copy_str(zone_out, zone_sz, zone);
			best = n;
		}
		p = end;
	}
	if (!best)
		return 0;
	{
		/* subname = everything left of ".<zone>"; it must be "_acme-challenge" (apex or
		 * wildcard-of-apex, the usual dedyn.io case) or "_acme-challenge.<labels>". */
		const char *label = "_acme-challenge";
		size_t llen = strlen(label);
		size_t qlen = strlen(qname);
		size_t zlen = strlen(zone_out);
		size_t left_len = (qlen > zlen && qname[qlen - zlen - 1] == '.') ?
		                  qlen - zlen - 1 : 0;
		if (left_len < llen || strncmp(qname, label, llen) != 0 ||
		    (left_len > llen && qname[llen] != '.') || left_len >= subname_sz)
			return 0;
		memcpy(subname_out, qname, left_len);
		subname_out[left_len] = '\0';
	}
	return 1;
}

static int cert_matches_domain(const acme_cert_info_t *ci, const char *domain)
{
	char cn[256];
	int i;

	if (!ci || !ci->ok || !domain || !*domain)
		return 0;
	if (ci->san_count > 0) {
		for (i = 0; i < ci->san_count; i++) {
			if (strcasecmp(ci->san_dns[i], domain) == 0)
				return 1;
		}
		return 0;
	}
	if (acme_subject_cn(ci->subject, cn, sizeof(cn)) && strcasecmp(cn, domain) == 0)
		return 1;
	return 0;
}

/* Flush a directory entry update (rename) to flash. Best effort. */
static void fsync_parent_dir(const char *path)
{
	char dir[512];
	char *slash;
	int dfd;

	snprintf(dir, sizeof(dir), "%s", path);
	slash = strrchr(dir, '/');
	if (!slash)
		return;
	if (slash == dir)
		slash[1] = '\0';
	else
		*slash = '\0';
	dfd = open(dir, O_RDONLY);
	if (dfd >= 0) {
		fsync(dfd);
		close(dfd);
	}
}

/* Create `path` fresh (never following a planted file/symlink), write, fsync. */
static int write_file_synced(const char *path, const char *content, size_t len, mode_t mode)
{
	int fd;
	size_t off = 0;

	unlink(path);
	fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, mode);
	if (fd < 0)
		return -1;
	if (fchmod(fd, mode) != 0) {
		close(fd);
		unlink(path);
		return -1;
	}
	while (off < len) {
		ssize_t n = write(fd, content + off, len - off);
		if (n <= 0) {
			close(fd);
			unlink(path);
			return -1;
		}
		off += (size_t)n;
	}
	if (fsync(fd) != 0 || close(fd) != 0) {
		unlink(path);
		return -1;
	}
	return 0;
}

/*
 * Install a matching key/cert pair for uhttpd. Both files are fully written and
 * fsync'ed as *.new before anything live is touched, the previous pair is kept
 * as *.bak (key 0600), then cert and key are renamed back-to-back. If the second
 * rename fails, the previous certificate is put back so uhttpd never ends up
 * with a mismatched pair.
 *
 * The certificate goes first, in both steps: a key.new without a crt.new says that the
 * power went between the two renames, and the i29-cert service finishes at the next start.
 */
static int install_cert_pair(const char *key_pem, size_t key_len,
                             const char *crt_pem, size_t crt_len)
{
	const char *key_new = UHTTPD_KEY_PATH ".new", *crt_new = UHTTPD_CERT_PATH ".new";
	const char *key_bak = UHTTPD_KEY_PATH ".bak", *crt_bak = UHTTPD_CERT_PATH ".bak";

	unlink(key_new);
	if (write_file_synced(crt_new, crt_pem, crt_len, 0644) != 0 ||
	    write_file_synced(key_new, key_pem, key_len, 0600) != 0) {
		unlink(key_new);
		unlink(crt_new);
		return -1;
	}
	/* Keep the previous pair (best effort) for manual recovery. */
	unlink(key_bak);
	unlink(crt_bak);
	if (link(UHTTPD_KEY_PATH, key_bak) == 0)
		chmod(key_bak, 0600);
	if (link(UHTTPD_CERT_PATH, crt_bak) != 0 && errno != ENOENT)
		fprintf(stderr, "i29acme: the former certificate is not kept: %s\n", strerror(errno));

	if (rename(crt_new, UHTTPD_CERT_PATH) != 0) {
		unlink(key_new);
		unlink(crt_new);
		return -1;
	}
	if (rename(key_new, UHTTPD_KEY_PATH) != 0) {
		/* Roll the certificate back to the one matching the still-live key. */
		if (access(crt_bak, F_OK) == 0)
			rename(crt_bak, UHTTPD_CERT_PATH);
		unlink(key_new);
		fsync_parent_dir(UHTTPD_CERT_PATH);
		return -1;
	}
	fsync_parent_dir(UHTTPD_CERT_PATH);
	return 0;
}

/* -------------------------------------------------------------------------
 * Live Router Runtime (#ifndef I29ACME_UNIT_TEST)
 * ------------------------------------------------------------------------- */
/* Read one physical config line. Return 1 for a complete line, -1 for an
 * over-long line that was discarded, and 0 at EOF. */
static int read_config_line(FILE *fp, char *line, size_t line_sz)
{
	size_t len;
	int c;

	if (!fp || !line || line_sz < 2 || !fgets(line, (int)line_sz, fp))
		return 0;
	len = strlen(line);
	if (len > 0 && line[len - 1] == '\n')
		return 1;

	/* A full buffer can still hold a complete final line or a line whose
	 * newline is the next byte. Only discard it if more content follows. */
	c = fgetc(fp);
	if (c == EOF || c == '\n')
		return 1;
	while (c != EOF && c != '\n')
		c = fgetc(fp);
	fprintf(stderr, "i29acme: ignoring over-long config line\n");
	line[0] = '\0';
	return -1;
}

/* The text of the config file with KID in it. Every other line stays as it is, also one that is too long to be read, and a
 * last line without a newline gets one: KID= would become a part of it. To be freed; NULL without memory. */
static char *config_text_with_kid(const char *text, const char *kid)
{
	size_t cap = strlen(text) + strlen(kid) + 8, len = 0;
	char *out = (char *)malloc(cap);
	int done = 0;

	if (!out)
		return NULL;
	while (*text) {
		size_t ll = strcspn(text, "\n");

		if (strncmp(text, "KID=", 4) != 0) {
			memcpy(out + len, text, ll);
			len += ll;
			out[len++] = '\n';
		} else if (!done) {
			len += (size_t)snprintf(out + len, cap - len, "KID=%s\n", kid);
			done = 1;
		}
		text += ll + (text[ll] == '\n');
	}
	if (!done)
		len += (size_t)snprintf(out + len, cap - len, "KID=%s\n", kid);
	out[len] = '\0';
	return out;
}

#ifndef I29ACME_UNIT_TEST

static volatile sig_atomic_t g_got_signal = 0;

static void on_sig(int sig)
{
	g_got_signal = sig;
}

#define FLEET_MAX_BODY (256U * 1024U)
#define ACME_MAX_BODY  (512U * 1024U)
#define FLEET_TIMEOUT_MS 4000

static void acme_secure_clear(void *ptr, size_t len)
{
	volatile unsigned char *p = (volatile unsigned char *)ptr;
	while (len--)
		*p++ = 0;
}

static int fleet_read_token(char token[129])
{
	unsigned char raw[130];
	size_t len, i;

	memset(raw, 0, sizeof(raw));
	memset(token, 0, 129);
	len = fread(raw, 1, sizeof(raw), stdin);
	if (ferror(stdin) || len == sizeof(raw))
		goto invalid;
	if (len > 0 && raw[len - 1] == '\n')
		len--;
	if (len < 8 || len > 128)
		goto invalid;
	for (i = 0; i < len; i++) {
		if (raw[i] < 0x21 || raw[i] > 0x7e || raw[i] == '\'' || raw[i] == '"')
			goto invalid;
	}
	if (!feof(stdin) && fgetc(stdin) != EOF)
		goto invalid;
	memcpy(token, raw, len);
	token[len] = '\0';
	acme_secure_clear(raw, sizeof(raw));
	return 0;
invalid:
	acme_secure_clear(raw, sizeof(raw));
	acme_secure_clear(token, 129);
	return -1;
}

typedef struct {
	long http_code;
	char *body;
	char *headers;
	size_t body_len;
} http_resp_t;

static void http_resp_free(http_resp_t *r)
{
	if (r->body)
		acme_secure_clear(r->body, r->body_len);
	free(r->body);
	free(r->headers);
	memset(r, 0, sizeof(*r));
}

typedef struct {
	int fd;
	int64_t until;	/* milliseconds of the monotonic clock: the whole request ends there, whatever the other end does */
} tls_line_t;

static int64_t now_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static int tls_send(void *ctx, const unsigned char *buf, size_t len)
{
	ssize_t n = send(((tls_line_t *)ctx)->fd, buf, len, MSG_NOSIGNAL);

	if (n >= 0)
		return (int)n;
	return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR ? MBEDTLS_ERR_SSL_WANT_WRITE : -1;
}

static int tls_recv(void *ctx, unsigned char *buf, size_t len)
{
	ssize_t n = recv(((tls_line_t *)ctx)->fd, buf, len, 0);

	if (n >= 0)
		return (int)n;
	return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR ? MBEDTLS_ERR_SSL_WANT_READ : -1;
}

/* Waits until the line can go on. 0 = it can, -1 = too late, or asked to stop */
static int tls_wait(const tls_line_t *l, int what)
{
	struct pollfd p = { l->fd, what == MBEDTLS_ERR_SSL_WANT_WRITE ? POLLOUT : POLLIN, 0 };
	int64_t left = l->until - now_ms();

	if (left <= 0 || g_got_signal)
		return -1;
	return poll(&p, 1, (int)left) > 0 ? 0 : -1;
}

static int tls_connect(tls_line_t *l, const char *host, const char *port, int numeric, int connect_ms)
{
	struct addrinfo hints, *list = NULL, *a;
	int64_t until = now_ms() + connect_ms;

	memset(&hints, 0, sizeof(hints));
	hints.ai_socktype = SOCK_STREAM;
	hints.ai_family = numeric ? AF_INET : AF_UNSPEC;
	hints.ai_flags = numeric ? AI_NUMERICHOST : 0;
	if (getaddrinfo(host, port, &hints, &list) != 0)
		return -1;
	l->fd = -1;
	for (a = list; a && l->fd < 0 && now_ms() < until; a = a->ai_next) {
		int err = 0, fd = socket(a->ai_family, a->ai_socktype | SOCK_CLOEXEC | SOCK_NONBLOCK, a->ai_protocol);
		socklen_t n = sizeof(err);
		struct pollfd p = { fd, POLLOUT, 0 };
		int64_t left = until - now_ms();

		if (fd < 0)
			continue;
		if (a->ai_next && left > 5000)
			left = 5000;	/* a silent IPv6 address leaves time for the others */
		if (connect(fd, a->ai_addr, a->ai_addrlen) == 0 ||
		    (errno == EINPROGRESS && poll(&p, 1, (int)left) > 0 && getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &n) == 0 && err == 0))
			l->fd = fd;
		else
			close(fd);
	}
	freeaddrinfo(list);
	return l->fd < 0 ? -1 : 0;
}

/* The key that the other end has just proven to hold, against the one that the owner has typed */
static int tls_pin_matches(const mbedtls_ssl_context *ssl, const char *pin)
{
	const mbedtls_x509_crt *crt = mbedtls_ssl_get_peer_cert(ssl);
	const uint8_t *spki;
	size_t spki_len;
	uint8_t hash[32];
	char b64[45];

	return crt && crt->tbs.p && acme_extract_spki_der(crt->tbs.p, crt->tbs.len, &spki, &spki_len) == 0 &&
	       mbedtls_sha256(spki, spki_len, hash, 0) == 0 && acme_base64_encode(hash, sizeof(hash), b64, sizeof(b64)) == 44 &&
	       strncmp(pin, "sha256//", 8) == 0 && strcmp(pin + 8, b64) == 0;
}

/*
 * One request on a connection of its own. `pin` NULL: the certificate must be good for the name, by the authorities of the image.
 * With a pin: the other end must hold that very key, whoever signed it, and it receives nothing of the request before that is known.
 * 0 = `out` holds the answer, whatever its code. Otherwise -1 and `why`.
 */
static int https_call(const char *method, const char *url, const char *const *hdr, const char *post_body, const char *pin,
                      int connect_ms, int total_ms, size_t max, http_resp_t *out, const char **why)
{
	mbedtls_ssl_context ssl;
	mbedtls_ssl_config conf;
	mbedtls_x509_crt ca;
	mbedtls_entropy_context entropy;
	mbedtls_ctr_drbg_context rng;
	tls_line_t line = { -1, 0 };
	http_answer_t ans;
	char host[254], port[6], *req = NULL, *buf = NULL;
	const char *path, *reason = "connection_failed";
	size_t path_len, req_len = 0, req_cap, off = 0, len = 0, cap = 0, i;
	size_t body_len = post_body ? strlen(post_body) : 0;
	int has_body = strcmp(method, "POST") == 0 || strcmp(method, "PUT") == 0 || (strcmp(method, "DELETE") == 0 && body_len);
	int rc = -1, r, closed = 0;

	memset(out, 0, sizeof(*out));
	line.until = now_ms() + total_ms;
	mbedtls_ssl_init(&ssl);
	mbedtls_ssl_config_init(&conf);
	mbedtls_x509_crt_init(&ca);
	mbedtls_entropy_init(&entropy);
	mbedtls_ctr_drbg_init(&rng);

	if (!http_split_url(url, host, sizeof(host), port, &path, &path_len)) {
		reason = "invalid_request";
		goto done;
	}
	req_cap = strlen(method) + path_len + strlen(host) + body_len + 256;
	for (i = 0; hdr && i < 3; i++)
		req_cap += hdr[i] ? strlen(hdr[i]) + 2 : 0;
	req = (char *)malloc(req_cap);
	if (!req)
		goto done;
	req_len = (size_t)snprintf(req, req_cap, "%s %s%.*s HTTP/1.1\r\nHost: %s%s%s\r\nUser-Agent: i29acme/1.2 (Tenda-i29-Pro)\r\n"
	                           "Accept: */*\r\nConnection: close\r\n", method, *path == '/' ? "" : "/", (int)path_len, path,
	                           host, strcmp(port, "443") ? ":" : "", strcmp(port, "443") ? port : "");
	for (i = 0; hdr && i < 3; i++) {
		if (!hdr[i] || !*hdr[i])
			continue;
		if (strpbrk(hdr[i], "\r\n")) {	/* a line of its own in the request */
			reason = "invalid_request";
			goto done;
		}
		req_len += (size_t)snprintf(req + req_len, req_cap - req_len, "%s\r\n", hdr[i]);
	}
	if (has_body)
		req_len += (size_t)snprintf(req + req_len, req_cap - req_len, "Content-Length: %zu\r\n", body_len);
	req_len += (size_t)snprintf(req + req_len, req_cap - req_len, "\r\n");
	if (has_body) {
		memcpy(req + req_len, post_body ? post_body : "", body_len);
		req_len += body_len;
	}

	if (psa_crypto_init() != PSA_SUCCESS ||	/* for TLS 1.3 */
	    mbedtls_ctr_drbg_seed(&rng, mbedtls_entropy_func, &entropy, (const uint8_t *)"i29acme-tls", 11) != 0 ||
	    mbedtls_ssl_config_defaults(&conf, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT) != 0)
		goto done;
	mbedtls_ssl_conf_rng(&conf, mbedtls_ctr_drbg_random, &rng);
	if (pin) {
		mbedtls_ssl_conf_authmode(&conf, MBEDTLS_SSL_VERIFY_NONE);	/* tls_pin_matches, below */
	} else {
		/* A positive number: that many of its certificates are of a kind that this library does not know */
		if (mbedtls_x509_crt_parse_file(&ca, ACME_CA_BUNDLE) < 0 || !ca.raw.p) {
			reason = "no_authorities";
			goto done;
		}
		mbedtls_ssl_conf_ca_chain(&conf, &ca, NULL);
		mbedtls_ssl_conf_authmode(&conf, MBEDTLS_SSL_VERIFY_REQUIRED);
	}
	if (mbedtls_ssl_setup(&ssl, &conf) != 0 || mbedtls_ssl_set_hostname(&ssl, pin ? NULL : host) != 0)
		goto done;
	if (tls_connect(&line, host, port, pin != NULL, connect_ms) != 0)
		goto done;
	mbedtls_ssl_set_bio(&ssl, &line, tls_send, tls_recv, NULL);
	while ((r = mbedtls_ssl_handshake(&ssl)) != 0) {
		if (r == MBEDTLS_ERR_X509_CERT_VERIFY_FAILED)
			reason = "certificate_refused";
		if ((r != MBEDTLS_ERR_SSL_WANT_READ && r != MBEDTLS_ERR_SSL_WANT_WRITE) || tls_wait(&line, r) != 0)
			goto done;
	}
	if (pin && !tls_pin_matches(&ssl, pin)) {
		reason = "fingerprint_mismatch";
		goto done;
	}

	while (off < req_len) {
		r = mbedtls_ssl_write(&ssl, (const unsigned char *)req + off, req_len - off);
		if (r > 0)
			off += (size_t)r;
		else if ((r != MBEDTLS_ERR_SSL_WANT_READ && r != MBEDTLS_ERR_SSL_WANT_WRITE) || tls_wait(&line, r) != 0)
			goto done;
	}
	for (;;) {
		if (cap - len < 4097) {
			size_t ncap = cap ? cap * 2 : 16384;
			char *nb;

			if (ncap > 2 * max + 65536) {	/* chunks of one byte, a header without end */
				reason = "response_too_large";
				goto done;
			}
			nb = (char *)malloc(ncap);
			if (!nb)
				goto done;
			if (buf) {
				memcpy(nb, buf, len);
				acme_secure_clear(buf, len);
				free(buf);
			}
			buf = nb;
			cap = ncap;
		}
		r = mbedtls_ssl_read(&ssl, (unsigned char *)buf + len, cap - len - 1);
		if (r == MBEDTLS_ERR_SSL_PEER_CLOSE_NOTIFY || (r == 0 && !pin)) {
			/* 0: the line was cut without a word under TLS. Small servers end their answers so, such as a webhook of a few
			 * lines; one that says its length must have given it all in any case. Another i29 says goodbye. */
			closed = 1;
		} else if (r > 0) {
			len += (size_t)r;
		} else if (r == MBEDTLS_ERR_SSL_RECEIVED_NEW_SESSION_TICKET) {
			continue;	/* TLS 1.3: a ticket for another time, between two parts of the answer */
		} else if (r == MBEDTLS_ERR_SSL_WANT_READ || r == MBEDTLS_ERR_SSL_WANT_WRITE) {
			if (tls_wait(&line, r) != 0)
				goto done;
			continue;
		} else {
			goto done;
		}
		r = http_answer(buf, len, closed, strcmp(method, "HEAD") == 0, max, &ans);
		if (r < 0) {
			if (ans.too_large)
				reason = "response_too_large";
			goto done;
		}
		if (r > 0)
			break;
	}
	out->http_code = ans.code;
	out->body_len = ans.body_len;
	out->headers = (char *)malloc(ans.head_len + 1);
	out->body = (char *)malloc(ans.body_len + 1);
	if (!out->headers || !out->body) {
		http_resp_free(out);
		goto done;
	}
	memcpy(out->headers, buf + ans.head, ans.head_len);
	out->headers[ans.head_len] = '\0';
	memcpy(out->body, buf + ans.body, ans.body_len);
	out->body[ans.body_len] = '\0';
	mbedtls_ssl_close_notify(&ssl);
	rc = 0;
done:
	if (why)
		*why = reason;
	if (line.fd >= 0)
		close(line.fd);
	mbedtls_ssl_free(&ssl);
	mbedtls_ssl_config_free(&conf);
	mbedtls_x509_crt_free(&ca);
	mbedtls_ctr_drbg_free(&rng);
	mbedtls_entropy_free(&entropy);
	if (req) {
		acme_secure_clear(req, req_cap);
		free(req);
	}
	if (buf) {
		acme_secure_clear(buf, len);
		free(buf);
	}
	return rc;
}

static int cmd_peer_get(const char *url, const char *pin)
{
	char token[129], auth[160];
	const char *const hdr[3] = { auth, NULL, NULL };
	const char *error = "connection_failed";
	http_resp_t resp;
	int result = 1;

	memset(token, 0, sizeof(token));
	memset(auth, 0, sizeof(auth));
	if (!acme_valid_peer_url(url) || !acme_valid_spki_pin(pin)) {
		printf("{\"_i29acme_error\":\"invalid_request\"}\n");
		return 2;
	}
	if (fleet_read_token(token) != 0) {
		printf("{\"_i29acme_error\":\"invalid_token\"}\n");
		return 2;
	}
	snprintf(auth, sizeof(auth), "Authorization: Bearer %s", token);
	if (https_call("GET", url, hdr, NULL, pin, FLEET_TIMEOUT_MS, FLEET_TIMEOUT_MS, FLEET_MAX_BODY, &resp, &error) == 0) {
		if (resp.http_code == 401 || resp.http_code == 403) {
			error = "token_refused";
		} else if (resp.http_code == 200 && resp.body_len > 0 && fwrite(resp.body, 1, resp.body_len, stdout) == resp.body_len) {
			if (resp.body[resp.body_len - 1] != '\n')
				putchar('\n');
			result = 0;
		} else {
			error = "invalid_response";
		}
		http_resp_free(&resp);
	}
	if (result)
		printf("{\"_i29acme_error\":\"%s\"}\n", error);
	acme_secure_clear(token, sizeof(token));
	acme_secure_clear(auth, sizeof(auth));
	return result;
}

static int http_req(const char *method, const char *url,
                    const char *hdr1, const char *hdr2, const char *hdr3,
                    const char *post_body, http_resp_t *out)
{
	const char *const hdr[3] = { hdr1, hdr2, hdr3 };

	return https_call(method, url, hdr, post_body, NULL, 15000, 45000, ACME_MAX_BODY, out, NULL);
}

static int atomic_write_file(const char *path, const char *content, size_t len, mode_t mode)
{
	char tmp[512];

	snprintf(tmp, sizeof(tmp), "%s.tmp.%d", path, (int)getpid());
	if (write_file_synced(tmp, content, len, mode) != 0)
		return -1;
	if (rename(tmp, path) != 0) {
		unlink(tmp);
		return -1;
	}
	fsync_parent_dir(path);
	return 0;
}

/*
 * Returns 0 when the leaf (first certificate of the PEM chain) carries the EC P-256
 * public point `pub` (uncompressed, as exported at key generation), -1 when the chain
 * does not parse, -2 on mismatch. Installing a mismatched pair would leave uhttpd
 * unable to serve HTTPS.
 */
static int acme_check_cert_key_pair(const char *crt_pem, size_t crt_len,
                                    const uint8_t *pub, size_t pub_len)
{
	mbedtls_x509_crt crt;
	uint8_t cert_pub[100];
	size_t cert_pub_len = 0;
	int rc = -2;

	mbedtls_x509_crt_init(&crt);
	if (mbedtls_x509_crt_parse(&crt, (const unsigned char *)crt_pem, crt_len + 1) != 0) {
		rc = -1;
	} else if (pub && pub_len > 0 &&
	           mbedtls_pk_get_type(&crt.pk) == MBEDTLS_PK_ECKEY) {
		mbedtls_ecp_keypair *ec = mbedtls_pk_ec(crt.pk);

		if (ec->grp.id == MBEDTLS_ECP_DP_SECP256R1 &&
		    mbedtls_ecp_point_write_binary(&ec->grp, &ec->Q, MBEDTLS_ECP_PF_UNCOMPRESSED,
		                                   &cert_pub_len, cert_pub, sizeof(cert_pub)) == 0 &&
		    cert_pub_len == pub_len && memcmp(cert_pub, pub, pub_len) == 0)
			rc = 0;
	}
	mbedtls_x509_crt_free(&crt);
	return rc;
}

/*
 * Collect dNSName ([2] IMPLICIT IA5String) entries from the parsed certificate. The
 * text from mbedtls_x509_crt_info() is not usable for this: it prints "dNSName : x"
 * lines, never "DNS:x". subject_alt_names keeps every GeneralName with its context tag.
 */
static void acme_collect_crt_sans(const mbedtls_x509_crt *crt, acme_cert_info_t *ci)
{
	const mbedtls_x509_sequence *cur;

	for (cur = &crt->subject_alt_names; cur != NULL; cur = cur->next) {
		if (cur->buf.p == NULL || cur->buf.len == 0)
			continue;
		if ((cur->buf.tag & 0xC0) != MBEDTLS_ASN1_CONTEXT_SPECIFIC || (cur->buf.tag & 0x1F) != 2)
			continue;
		acme_cert_add_san(ci, cur->buf.p, cur->buf.len);
	}
	/* mbedTLS prints SANs on continuation lines, leaving san_line empty: rebuild it. */
	if (!ci->san_line[0] && ci->san_count > 0) {
		size_t off = 0;
		int i;
		for (i = 0; i < ci->san_count && off < sizeof(ci->san_line); i++) {
			int w = snprintf(ci->san_line + off, sizeof(ci->san_line) - off, "%s%s",
			                 i ? ", " : "", ci->san_dns[i]);
			if (w < 0)
				break;
			off += (size_t)w;
		}
	}
}

static int inspect_cert_file(const char *path, acme_cert_info_t *ci)
{
	mbedtls_x509_crt crt;
	char info[2048];
	uint8_t hash[32];
	char b64[45];
	const uint8_t *spki;
	size_t spki_len;
	int rc;

	memset(ci, 0, sizeof(*ci));
	mbedtls_x509_crt_init(&crt);
	rc = mbedtls_x509_crt_parse_file(&crt, path);
	if (rc != 0) {
		mbedtls_x509_crt_free(&crt);
		snprintf(ci->error, sizeof(ci->error), "Cannot parse X.509 certificate (-0x%04x)", (unsigned)(-rc));
		return -1;
	}
	rc = mbedtls_x509_crt_info(info, sizeof(info), "", &crt);
	if (rc < 0) {
		mbedtls_x509_crt_free(&crt);
		snprintf(ci->error, sizeof(ci->error), "Cannot format X.509 info");
		return -1;
	}
	if (!parse_x509_crt_info_text(info, time(NULL), ci)) {
		mbedtls_x509_crt_free(&crt);
		return -1;
	}
	acme_collect_crt_sans(&crt, ci);
	if (!crt.tbs.p || acme_extract_spki_der(crt.tbs.p, crt.tbs.len, &spki, &spki_len) != 0 ||
	    mbedtls_sha256(spki, spki_len, hash, 0) != 0 ||
	    acme_base64_encode(hash, sizeof(hash), b64, sizeof(b64)) != 44) {
		mbedtls_x509_crt_free(&crt);
		ci->ok = 0;
		snprintf(ci->error, sizeof(ci->error), "Cannot extract certificate SPKI fingerprint");
		return -1;
	}
	snprintf(ci->spki_sha256, sizeof(ci->spki_sha256), "sha256//%s", b64);
	memset(hash, 0, sizeof(hash));
	mbedtls_x509_crt_free(&crt);
	return 0;
}

static void write_status_json(const char *path, const char *stage, const char *action,
                              int ok, const char *msg, int days_left, const char *domain)
{
	char e_stage[64], e_act[32], e_msg[256], e_dom[256], buf[1280];
	int n;

	json_escape(stage, e_stage, sizeof(e_stage));
	json_escape(action, e_act, sizeof(e_act));
	json_escape(msg, e_msg, sizeof(e_msg));
	json_escape(domain ? domain : "", e_dom, sizeof(e_dom));
	n = snprintf(buf, sizeof(buf),
	             "{\"ok\":%s,\"stage\":\"%s\",\"action\":\"%s\",\"domain\":\"%s\","
	             "\"days_left\":%d,\"updated\":%lld,\"message\":\"%s\"}\n",
	             ok ? "true" : "false", e_stage, e_act, e_dom,
	             days_left, (long long)time(NULL), e_msg);
	if (n > 0 && (size_t)n < sizeof(buf))
		atomic_write_file(path, buf, (size_t)n, 0644);
}

static void print_cert_info_json(const acme_cert_info_t *ci)
{
	char esub[384], eiss[384], esan[384], enb[64], ena[64], epin[64], eerr[256];

	if (!ci->ok) {
		json_escape(ci->error, eerr, sizeof(eerr));
		printf("{\"ok\":false,\"error\":\"%s\"}\n", eerr);
		return;
	}
	json_escape(ci->subject, esub, sizeof(esub));
	json_escape(ci->issuer, eiss, sizeof(eiss));
	json_escape(ci->san_line, esan, sizeof(esan));
	json_escape(ci->not_before, enb, sizeof(enb));
	json_escape(ci->not_after, ena, sizeof(ena));
	json_escape(ci->spki_sha256, epin, sizeof(epin));
	printf("{\"ok\":true,\"subject\":\"%s\",\"issuer\":\"%s\",\"san\":\"%s\","
	       "\"not_before\":\"%s\",\"not_after\":\"%s\",\"days_left\":%d,\"self_signed\":%s,"
	       "\"spki_sha256\":\"%s\"}\n",
	       esub, eiss, esan, enb, ena, ci->days_left, ci->self_signed ? "true" : "false", epin);
}

static int load_config(acme_cfg_t *cfg)
{
	FILE *fp;
	char line[768];
	int line_rc;

	acme_cfg_init(cfg);
	fp = fopen(ACME_CFG_PATH, "r");
	if (!fp)
		return -1;
	while ((line_rc = read_config_line(fp, line, sizeof(line))) != 0) {
		if (line_rc > 0)
			acme_parse_config_line(line, cfg);
	}
	fclose(fp);
	return 0;
}

static int save_config_kid(const char *kid)
{
	static char text[65536];
	FILE *fp = fopen(ACME_CFG_PATH, "r");
	size_t n;
	char *out;
	int rc;

	if (!fp)
		return -1;
	n = fread(text, 1, sizeof(text) - 1, fp);
	rc = ferror(fp) || !feof(fp);	/* never write back a file that was not read to its end */
	fclose(fp);
	if (rc)
		return -1;
	text[n] = '\0';
	out = config_text_with_kid(text, kid);
	if (!out)
		return -1;
	rc = atomic_write_file(ACME_CFG_PATH, out, strlen(out), 0600);
	free(out);
	return rc;
}

/* Compute JWK JSON + RFC 7638 thumbprint base64url from P-256 pk context */
static int ec_key_jwk(mbedtls_pk_context *pk, char *jwk_out, size_t jwk_sz,
                      char *thumb_b64_out, size_t thumb_sz)
{
	const mbedtls_ecp_keypair *ec = mbedtls_pk_ec(*pk);
	uint8_t xy[65];
	size_t olen = 0;
	char xb[64], yb[64];
	uint8_t digest[32];

	if (!ec || mbedtls_ecp_point_write_binary(&ec->grp, &ec->Q, MBEDTLS_ECP_PF_UNCOMPRESSED,
	                                          &olen, xy, sizeof(xy)) != 0 || olen != 65 || xy[0] != 0x04)
		return -1;
	if (b64url_encode(xy + 1, 32, xb, sizeof(xb)) < 0)
		return -1;
	if (b64url_encode(xy + 33, 32, yb, sizeof(yb)) < 0)
		return -1;
	if (acme_build_jwk(xb, yb, jwk_out, jwk_sz) < 0)
		return -1;
	if (mbedtls_sha256((const uint8_t *)jwk_out, strlen(jwk_out), digest, 0) != 0)
		return -1;
	if (b64url_encode(digest, 32, thumb_b64_out, thumb_sz) < 0)
		return -1;
	return 0;
}

static int jws_sign_es256(mbedtls_pk_context *pk, mbedtls_ctr_drbg_context *ctr_drbg,
                          const char *url, const char *nonce, const char *kid,
                          const char *jwk_json, const char *payload,
                          char **jws_out)
{
	char e_url[600], e_nonce[256], e_kid[600];
	char prot_json[2048];
	char *prot_b64 = NULL, *pay_b64 = NULL, *sig_b64 = NULL, *sign_input = NULL, *out = NULL;
	uint8_t hash[32], raw_sig[64];
	mbedtls_mpi r, s;
	mbedtls_ecp_keypair *ec = mbedtls_pk_ec(*pk);
	size_t plen, slen;
	int rc = -1;

	*jws_out = NULL;
	if (!ec)
		return -1;
	json_escape(url, e_url, sizeof(e_url));
	json_escape(nonce, e_nonce, sizeof(e_nonce));
	if (kid && *kid) {
		json_escape(kid, e_kid, sizeof(e_kid));
		snprintf(prot_json, sizeof(prot_json),
		         "{\"alg\":\"ES256\",\"kid\":\"%s\",\"nonce\":\"%s\",\"url\":\"%s\"}",
		         e_kid, e_nonce, e_url);
	} else {
		snprintf(prot_json, sizeof(prot_json),
		         "{\"alg\":\"ES256\",\"jwk\":%s,\"nonce\":\"%s\",\"url\":\"%s\"}",
		         jwk_json, e_nonce, e_url);
	}

	plen = strlen(payload ? payload : "");
	prot_b64 = (char *)malloc(strlen(prot_json) * 2 + 8);
	pay_b64 = (char *)malloc(plen * 2 + 8);
	sig_b64 = (char *)malloc(128);
	if (!prot_b64 || !pay_b64 || !sig_b64)
		goto done;

	if (b64url_encode((const uint8_t *)prot_json, strlen(prot_json), prot_b64, strlen(prot_json) * 2 + 8) < 0)
		goto done;
	if (b64url_encode((const uint8_t *)(payload ? payload : ""), plen, pay_b64, plen * 2 + 8) < 0)
		goto done;

	slen = strlen(prot_b64) + 1 + strlen(pay_b64);
	sign_input = (char *)malloc(slen + 1);
	if (!sign_input)
		goto done;
	snprintf(sign_input, slen + 1, "%s.%s", prot_b64, pay_b64);

	if (mbedtls_sha256((const uint8_t *)sign_input, slen, hash, 0) != 0)
		goto done;

	mbedtls_mpi_init(&r);
	mbedtls_mpi_init(&s);
	if (mbedtls_ecdsa_sign(&ec->grp, &r, &s, &ec->d, hash, 32,
	                       mbedtls_ctr_drbg_random, ctr_drbg) != 0 ||
	    mbedtls_mpi_write_binary(&r, raw_sig, 32) != 0 ||
	    mbedtls_mpi_write_binary(&s, raw_sig + 32, 32) != 0) {
		mbedtls_mpi_free(&r);
		mbedtls_mpi_free(&s);
		goto done;
	}
	mbedtls_mpi_free(&r);
	mbedtls_mpi_free(&s);

	if (b64url_encode(raw_sig, 64, sig_b64, 128) < 0)
		goto done;

	size_t out_cap = strlen(prot_b64) + strlen(pay_b64) + strlen(sig_b64) + 64;
	out = (char *)malloc(out_cap);
	if (!out)
		goto done;
	snprintf(out, out_cap,
	         "{\"protected\":\"%s\",\"payload\":\"%s\",\"signature\":\"%s\"}",
	         prot_b64, pay_b64, sig_b64);
	*jws_out = out;
	out = NULL;
	rc = 0;

done:
	free(prot_b64);
	free(pay_b64);
	free(sig_b64);
	free(sign_input);
	free(out);
	return rc;
}

typedef struct {
	mbedtls_pk_context acct_pk;
	mbedtls_ctr_drbg_context ctr_drbg;
	mbedtls_entropy_context entropy;
	char jwk_json[512];
	char thumb_b64[64];
	char kid[512];
	char nonce[256];
	char new_nonce_url[512];
	char new_acct_url[512];
	char new_order_url[512];
} acme_ctx_t;

static int acme_fetch_nonce(acme_ctx_t *ctx)
{
	http_resp_t resp;
	int rc;

	rc = http_req("HEAD", ctx->new_nonce_url, NULL, NULL, NULL, NULL, &resp);
	if (rc != 0 || resp.http_code < 200 || resp.http_code >= 300 ||
	    !acme_parse_header(resp.headers, "Replay-Nonce", ctx->nonce, sizeof(ctx->nonce))) {
		http_resp_free(&resp);
		return -1;
	}
	http_resp_free(&resp);
	return 0;
}

static int acme_signed_post(acme_ctx_t *ctx, const char *url, const char *payload,
                            int use_jwk, http_resp_t *resp_out, const char *accept_hdr)
{
	char *jws = NULL;
	char new_nonce[256];

	for (int attempt = 0; attempt < 2; attempt++) {
		if (!ctx->nonce[0] && acme_fetch_nonce(ctx) != 0)
			return -1;
		if (jws_sign_es256(&ctx->acct_pk, &ctx->ctr_drbg, url, ctx->nonce,
		                   use_jwk ? NULL : ctx->kid, ctx->jwk_json, payload, &jws) != 0)
			return -1;
		ctx->nonce[0] = '\0'; /* each nonce is single-use */
		int rc = http_req("POST", url, "Content-Type: application/jose+json", accept_hdr, NULL, jws, resp_out);
		free(jws);
		jws = NULL;
		if (rc != 0)
			return -1;
		if (acme_parse_header(resp_out->headers, "Replay-Nonce", new_nonce, sizeof(new_nonce)))
			copy_str(ctx->nonce, sizeof(ctx->nonce), new_nonce);
		if (resp_out->http_code == 400 && resp_out->body && strstr(resp_out->body, "badNonce") && attempt == 0) {
			http_resp_free(resp_out);
			continue;
		}
		return 0;
	}
	return -1;
}

/*
 * Generate CSR DER in out_b64 (Base64URL), and domain EC P-256 key PEM in key_pem.
 * When pub_out is given, also export the uncompressed public point (65 bytes) so the
 * issued certificate can later be matched against this key.
 */
static int generate_domain_key_and_csr(acme_ctx_t *ctx, const char *domain,
                                       char *key_pem, size_t key_pem_sz,
                                       char *csr_b64, size_t csr_b64_sz,
                                       uint8_t *pub_out, size_t pub_sz, size_t *pub_len)
{
	mbedtls_pk_context dpk;
	mbedtls_x509write_csr req;
	uint8_t san_der[300];
	uint8_t csr_der[2048];
	char base_dom[256], subject[300];
	size_t san_len;
	int der_len, rc = -1;

	acme_base_domain(domain, base_dom, sizeof(base_dom));
	if (!acme_csr_subject(base_dom, subject, sizeof(subject)))
		return -1;
	san_len = acme_build_san_ext(domain, san_der, sizeof(san_der));
	if (san_len == 0)
		return -1;

	mbedtls_pk_init(&dpk);
	mbedtls_x509write_csr_init(&req);

	if (mbedtls_pk_setup(&dpk, mbedtls_pk_info_from_type(MBEDTLS_PK_ECKEY)) != 0 ||
	    mbedtls_ecp_gen_key(MBEDTLS_ECP_DP_SECP256R1, mbedtls_pk_ec(dpk),
	                        mbedtls_ctr_drbg_random, &ctx->ctr_drbg) != 0)
		goto done;

	if (mbedtls_pk_write_key_pem(&dpk, (unsigned char *)key_pem, key_pem_sz) != 0)
		goto done;
	if (pub_out && pub_len) {
		mbedtls_ecp_keypair *ec = mbedtls_pk_ec(dpk);

		if (mbedtls_ecp_point_write_binary(&ec->grp, &ec->Q, MBEDTLS_ECP_PF_UNCOMPRESSED,
		                                   pub_len, pub_out, pub_sz) != 0)
			goto done;
	}

	mbedtls_x509write_csr_set_md_alg(&req, MBEDTLS_MD_SHA256);
	mbedtls_x509write_csr_set_key(&req, &dpk);
	if (subject[0] &&
	    mbedtls_x509write_csr_set_subject_name(&req, subject) != 0)
		goto done;
	if (mbedtls_x509write_csr_set_extension(&req, "\x55\x1d\x11", 3, 0, san_der, san_len) != 0)
		goto done;

	der_len = mbedtls_x509write_csr_der(&req, csr_der, sizeof(csr_der),
	                                    mbedtls_ctr_drbg_random, &ctx->ctr_drbg);
	if (der_len <= 0)
		goto done;
	/* mbedtls_x509write_csr_der writes backwards from the end of csr_der */
	if (b64url_encode(csr_der + sizeof(csr_der) - (size_t)der_len, (size_t)der_len,
	                  csr_b64, csr_b64_sz) < 0)
		goto done;

	rc = 0;

done:
	mbedtls_x509write_csr_free(&req);
	mbedtls_pk_free(&dpk);
	return rc;
}

/* -------------------------------------------------------------------------
 * DNS-01 Providers (cloudflare, duckdns, desec, webhook)
 * ------------------------------------------------------------------------- */
typedef struct {
	int active;
	char fqdn[300];
	char zone_id[128];
	char record_id[128];
} dns_state_t;

static int dns_cloudflare(const acme_cfg_t *cfg, int add, const char *txt_val, dns_state_t *st, char *err, size_t err_sz)
{
	http_resp_t resp;
	char auth_hdr[600], url[768], body[768], e_fqdn[320], e_txt[160];

	if (!cfg->zone_id[0]) {
		snprintf(err, err_sz, "Cloudflare provider requires ZONE_ID");
		return -1;
	}
	snprintf(auth_hdr, sizeof(auth_hdr), "Authorization: Bearer %s", cfg->api_token);
	if (add) {
		json_escape(st->fqdn, e_fqdn, sizeof(e_fqdn));
		json_escape(txt_val, e_txt, sizeof(e_txt));
		snprintf(url, sizeof(url), "https://api.cloudflare.com/client/v4/zones/%s/dns_records", cfg->zone_id);
		snprintf(body, sizeof(body),
		         "{\"type\":\"TXT\",\"name\":\"%s\",\"content\":\"\\\"%s\\\"\",\"ttl\":60}",
		         e_fqdn, e_txt);
		if (http_req("POST", url, auth_hdr, "Content-Type: application/json", NULL, body, &resp) != 0 ||
		    resp.http_code < 200 || resp.http_code >= 300 || !resp.body || !strstr(resp.body, "\"success\":true")) {
			snprintf(err, err_sz, "Cloudflare TXT create failed (HTTP %ld)", resp.http_code);
			http_resp_free(&resp);
			return -1;
		}
		/* Cloudflare: {"result":{"id":"<record id>",...},"success":true,...} */
		json_find_nested_string(resp.body, "result", "id", st->record_id, sizeof(st->record_id));
		http_resp_free(&resp);
		st->active = 1;
		return 0;
	}
	if (!st->record_id[0]) {
		json_escape(st->fqdn, e_fqdn, sizeof(e_fqdn));
		snprintf(url, sizeof(url),
		         "https://api.cloudflare.com/client/v4/zones/%s/dns_records?type=TXT&name=%s",
		         cfg->zone_id, e_fqdn);
		if (http_req("GET", url, auth_hdr, NULL, NULL, NULL, &resp) == 0 &&
		    resp.http_code >= 200 && resp.http_code < 300 && resp.body)
			cloudflare_find_record_id(resp.body, txt_val, st->record_id, sizeof(st->record_id));
		http_resp_free(&resp);
	}
	if (st->record_id[0]) {
		snprintf(url, sizeof(url), "https://api.cloudflare.com/client/v4/zones/%s/dns_records/%s",
		         cfg->zone_id, st->record_id);
		http_req("DELETE", url, auth_hdr, NULL, NULL, NULL, &resp);
		http_resp_free(&resp);
	}
	st->active = 0;
	return 0;
}

static int dns_duckdns(const acme_cfg_t *cfg, int add, const char *txt_val, dns_state_t *st, char *err, size_t err_sz)
{
	http_resp_t resp;
	char base[256], sub[128], url[1200];

	acme_base_domain(cfg->domain, base, sizeof(base));
	size_t blen = strlen(base);
	if (blen <= 12 || strcmp(base + blen - 12, ".duckdns.org") != 0) {
		snprintf(err, err_sz, "DuckDNS domain must end with .duckdns.org");
		return -1;
	}
	size_t slen = blen - 12;
	if (slen >= sizeof(sub))
		slen = sizeof(sub) - 1;
	memcpy(sub, base, slen);
	sub[slen] = '\0';
	/* Both go into the query string unescaped: allow only their documented charsets. */
	if (strspn(sub, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.") != strlen(sub) ||
	    !cfg->api_token[0] ||
	    strspn(cfg->api_token, "abcdefABCDEF0123456789-") != strlen(cfg->api_token)) {
		snprintf(err, err_sz, "Invalid DuckDNS subdomain or token format");
		return -1;
	}

	if (add) {
		snprintf(url, sizeof(url), "https://www.duckdns.org/update?domains=%s&token=%s&txt=%s",
		         sub, cfg->api_token, txt_val);
		if (http_req("GET", url, NULL, NULL, NULL, NULL, &resp) != 0 ||
		    resp.http_code < 200 || resp.http_code >= 300 || !resp.body || strncmp(resp.body, "OK", 2) != 0) {
			snprintf(err, err_sz, "DuckDNS TXT update failed (HTTP %ld)", resp.http_code);
			http_resp_free(&resp);
			return -1;
		}
		http_resp_free(&resp);
		st->active = 1;
		return 0;
	}
	snprintf(url, sizeof(url), "https://www.duckdns.org/update?domains=%s&token=%s&txt=clear&clear=true",
	         sub, cfg->api_token);
	http_req("GET", url, NULL, NULL, NULL, NULL, &resp);
	http_resp_free(&resp);
	st->active = 0;
	return 0;
}

static int dns_desec(const acme_cfg_t *cfg, int add, const char *txt_val, dns_state_t *st, char *err, size_t err_sz)
{
	http_resp_t resp;
	char auth_hdr[600], zone[256], subname[300], url[640], body[640], e_txt[160];

	snprintf(auth_hdr, sizeof(auth_hdr), "Authorization: Token %s", cfg->api_token);
	if (http_req("GET", "https://desec.io/api/v1/domains/", auth_hdr, NULL, NULL, NULL, &resp) != 0 ||
	    resp.http_code < 200 || resp.http_code >= 300 || !resp.body ||
	    !desec_split_zone(st->fqdn, resp.body, zone, sizeof(zone), subname, sizeof(subname))) {
		snprintf(err, err_sz, "deSEC registered zone lookup failed");
		http_resp_free(&resp);
		return -1;
	}
	http_resp_free(&resp);
	snprintf(url, sizeof(url), "https://desec.io/api/v1/domains/%s/rrsets/%s/TXT/",
	         zone, subname);
	if (add) {
		json_escape(txt_val, e_txt, sizeof(e_txt));
		snprintf(body, sizeof(body),
		         "{\"subname\":\"%s\",\"type\":\"TXT\",\"ttl\":3600,\"records\":[\"\\\"%s\\\"\"]}",
		         subname, e_txt);
		if (http_req("PUT", url, auth_hdr, "Content-Type: application/json", NULL, body, &resp) != 0 ||
		    resp.http_code < 200 || resp.http_code >= 300) {
			snprintf(err, err_sz, "deSEC TXT PUT failed (HTTP %ld)", resp.http_code);
			http_resp_free(&resp);
			return -1;
		}
		http_resp_free(&resp);
		st->active = 1;
		return 0;
	}
	http_req("DELETE", url, auth_hdr, NULL, NULL, NULL, &resp);
	http_resp_free(&resp);
	st->active = 0;
	return 0;
}

static int dns_webhook(const acme_cfg_t *cfg, int add, const char *txt_val, dns_state_t *st, char *err, size_t err_sz)
{
	http_resp_t resp;
	char auth_hdr[600], body[1024], e_fqdn[320], e_dom[256], e_txt[160];

	if (strncmp(cfg->webhook_url, "https://", 8) != 0) {
		snprintf(err, err_sz, "Webhook provider requires https:// WEBHOOK_URL");
		return -1;
	}
	json_escape(st->fqdn, e_fqdn, sizeof(e_fqdn));
	json_escape(cfg->domain, e_dom, sizeof(e_dom));
	json_escape(txt_val ? txt_val : "", e_txt, sizeof(e_txt));
	snprintf(auth_hdr, sizeof(auth_hdr), "Authorization: Bearer %s", cfg->api_token);
	snprintf(body, sizeof(body),
	         "{\"action\":\"%s\",\"domain\":\"%s\",\"fqdn\":\"%s\",\"value\":\"%s\"}",
	         add ? "present" : "cleanup", e_dom, e_fqdn, e_txt);
	if (http_req("POST", cfg->webhook_url, cfg->api_token[0] ? auth_hdr : NULL,
	             "Content-Type: application/json", NULL, body, &resp) != 0 ||
	    (add && (resp.http_code < 200 || resp.http_code >= 300))) {
		if (add) {
			snprintf(err, err_sz, "Webhook TXT %s failed (HTTP %ld)", add ? "present" : "cleanup", resp.http_code);
			http_resp_free(&resp);
			return -1;
		}
	}
	http_resp_free(&resp);
	st->active = add ? 1 : 0;
	return 0;
}

static int dns_dispatch(const acme_cfg_t *cfg, int add, const char *txt_val, dns_state_t *st, char *err, size_t err_sz)
{
	char base[256];

	acme_base_domain(cfg->domain, base, sizeof(base));
	snprintf(st->fqdn, sizeof(st->fqdn), "_acme-challenge.%s", base);
	if (strcmp(cfg->provider, "cloudflare") == 0)
		return dns_cloudflare(cfg, add, txt_val, st, err, err_sz);
	if (strcmp(cfg->provider, "duckdns") == 0)
		return dns_duckdns(cfg, add, txt_val, st, err, err_sz);
	if (strcmp(cfg->provider, "desec") == 0)
		return dns_desec(cfg, add, txt_val, st, err, err_sz);
	if (strcmp(cfg->provider, "webhook") == 0)
		return dns_webhook(cfg, add, txt_val, st, err, err_sz);
	snprintf(err, err_sz, "Unsupported DNS provider");
	return -1;
}

/* -------------------------------------------------------------------------
 * Commands: self-test, issue, renew
 * ------------------------------------------------------------------------- */
static int cmd_self_test(int staging)
{
	acme_ctx_t ctx;
	mbedtls_pk_context pk;
	char jwk[512], thumb[64], *jws = NULL;
	char key_pem[2048], csr_b64[4096];
	http_resp_t resp;
	acme_cert_info_t ci;
	const char *dir_url = staging ? ACME_STAGING_DIR : ACME_PROD_DIR;
	int rc = 1;

	memset(&ctx, 0, sizeof(ctx));
	mbedtls_pk_init(&pk);
	mbedtls_pk_init(&ctx.acct_pk);
	mbedtls_entropy_init(&ctx.entropy);
	mbedtls_ctr_drbg_init(&ctx.ctr_drbg);

	if (mbedtls_ctr_drbg_seed(&ctx.ctr_drbg, mbedtls_entropy_func, &ctx.entropy,
	                          (const uint8_t *)"i29acme-selftest", 16) != 0) {
		printf("{\"ok\":false,\"error\":\"CTR_DRBG init failed\"}\n");
		goto out;
	}
	if (mbedtls_pk_setup(&pk, mbedtls_pk_info_from_type(MBEDTLS_PK_ECKEY)) != 0 ||
	    mbedtls_ecp_gen_key(MBEDTLS_ECP_DP_SECP256R1, mbedtls_pk_ec(pk),
	                        mbedtls_ctr_drbg_random, &ctx.ctr_drbg) != 0 ||
	    ec_key_jwk(&pk, jwk, sizeof(jwk), thumb, sizeof(thumb)) != 0) {
		printf("{\"ok\":false,\"error\":\"EC P-256 keygen/JWK failed\"}\n");
		goto out;
	}
	if (generate_domain_key_and_csr(&ctx, "test.example.invalid",
	                                key_pem, sizeof(key_pem), csr_b64, sizeof(csr_b64),
	                                NULL, 0, NULL) != 0) {
		printf("{\"ok\":false,\"error\":\"CSR generation failed\"}\n");
		goto out;
	}
	if (jws_sign_es256(&pk, &ctx.ctr_drbg, dir_url, "testnonce123", NULL, jwk, "{}", &jws) != 0) {
		printf("{\"ok\":false,\"error\":\"ES256 JWS sign failed\"}\n");
		goto out;
	}
	free(jws);
	jws = NULL;

	if (http_req("GET", dir_url, NULL, NULL, NULL, NULL, &resp) != 0 || resp.http_code != 200 ||
	    !json_find_string(resp.body, "newNonce", ctx.new_nonce_url, sizeof(ctx.new_nonce_url))) {
		printf("{\"ok\":false,\"error\":\"ACME directory fetch failed (HTTP %ld)\"}\n", resp.http_code);
		http_resp_free(&resp);
		goto out;
	}
	http_resp_free(&resp);

	if (acme_fetch_nonce(&ctx) != 0) {
		printf("{\"ok\":false,\"error\":\"ACME Replay-Nonce fetch failed\"}\n");
		goto out;
	}

	int has_cert = (inspect_cert_file(UHTTPD_CERT_PATH, &ci) == 0);
	printf("{\"ok\":true,\"staging\":%s,\"jwk_thumbprint_len\":%zu,\"csr_b64_len\":%zu,"
	       "\"nonce_ok\":true,\"cert_ok\":%s,\"cert_days_left\":%d}\n",
	       staging ? "true" : "false", strlen(thumb), strlen(csr_b64),
	       has_cert ? "true" : "false", has_cert ? ci.days_left : 0);
	rc = 0;

out:
	mbedtls_pk_free(&pk);
	mbedtls_ctr_drbg_free(&ctx.ctr_drbg);
	mbedtls_entropy_free(&ctx.entropy);
	return rc;
}

/*
 * Single-instance lock: an flock()ed lock file that is never unlinked (unlinking while
 * another run has it open would let two runs hold locks on different inodes). The kernel
 * drops the lock when the process exits, so a crashed run never leaves a stale lock.
 * The file also carries our PID for rpcd's "running" indicator; it is emptied on exit.
 */
static int g_lock_fd = -1;

static int acquire_pid_lock(void)
{
	char pbuf[32];
	int fd = open(ACME_PID_PATH, O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC, 0644);
	ssize_t len;

	if (fd < 0)
		return -1;
	if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
		close(fd);
		return -1;	/* another run is in progress */
	}
	len = snprintf(pbuf, sizeof(pbuf), "%ld\n", (long)getpid());
	if (ftruncate(fd, 0) != 0 || pwrite(fd, pbuf, (size_t)len, 0) != len) {
		close(fd);
		return -1;
	}
	g_lock_fd = fd;
	return 0;
}

static void release_pid_lock(void)
{
	if (g_lock_fd >= 0) {
		if (ftruncate(g_lock_fd, 0) != 0) {
			/* best effort: rpcd also checks /proc/<pid> */
		}
		close(g_lock_fd);	/* releases the flock */
		g_lock_fd = -1;
	}
}

static int cmd_issue_or_renew(int force)
{
	acme_cfg_t cfg;
	acme_cert_info_t ci;
	acme_ctx_t ctx;
	dns_state_t dns_st;
	http_resp_t resp;
	char err[256] = "";
	int rc = 1;

	memset(&ctx, 0, sizeof(ctx));
	memset(&dns_st, 0, sizeof(dns_st));
	mbedtls_pk_init(&ctx.acct_pk);
	mbedtls_entropy_init(&ctx.entropy);
	mbedtls_ctr_drbg_init(&ctx.ctr_drbg);

	if (acquire_pid_lock() != 0) {
		printf("{\"ok\":false,\"error\":\"Another i29acme instance is already running\"}\n");
		return 1;
	}

	if (load_config(&cfg) != 0) {
		snprintf(err, sizeof(err), "Missing %s", ACME_CFG_PATH);
		goto fail;
	}
	if (!cfg.enabled && !force) {
		write_status_json(ACME_TMP_STAT_PATH, "idle", "skipped", 1, "ACME automation disabled", 0, cfg.domain);
		printf("{\"ok\":true,\"action\":\"skipped\",\"reason\":\"disabled\"}\n");
		rc = 0;
		goto cleanup;
	}
	if (!acme_valid_domain(cfg.domain) || !acme_valid_email(cfg.email) ||
	    !acme_valid_provider(cfg.provider) || !cfg.api_token[0]) {
		snprintf(err, sizeof(err), "Incomplete or invalid ACME config (domain/provider/token)");
		goto fail;
	}

	if (!force && inspect_cert_file(UHTTPD_CERT_PATH, &ci) == 0 &&
	    !ci.self_signed && cert_matches_domain(&ci, cfg.domain) && ci.days_left > cfg.renew_days) {
		write_status_json(ACME_TMP_STAT_PATH, "valid", "skipped", 1,
		                  "Certificate still valid; renewal not due", ci.days_left, cfg.domain);
		printf("{\"ok\":true,\"action\":\"skipped\",\"days_left\":%d}\n", ci.days_left);
		rc = 0;
		goto cleanup;
	}

	mkdir(ACME_CFG_DIR, 0700);
	chmod(ACME_CFG_DIR, 0700);

	write_status_json(ACME_TMP_STAT_PATH, "init", "running", 1, "Initializing ACME client", 0, cfg.domain);
	if (mbedtls_ctr_drbg_seed(&ctx.ctr_drbg, mbedtls_entropy_func, &ctx.entropy,
	                          (const uint8_t *)"i29acme-v1", 10) != 0) {
		snprintf(err, sizeof(err), "RNG seed failed");
		goto fail;
	}

	/* Load or generate P-256 account key */
	if (mbedtls_pk_parse_keyfile(&ctx.acct_pk, ACME_ACCT_KEY_PATH, NULL, mbedtls_ctr_drbg_random, &ctx.ctr_drbg) != 0) {
		unsigned char acct_pem[2048];
		/* Only create a key when none exists: overwriting an existing-but-unreadable key
		 * (transient I/O error, partial write) orphans the ACME account and burns the
		 * CA's new-account rate limit. */
		if (access(ACME_ACCT_KEY_PATH, F_OK) == 0) {
			snprintf(err, sizeof(err), "Existing ACME account key is unreadable; not replacing it");
			goto fail;
		}
		mbedtls_pk_free(&ctx.acct_pk);
		mbedtls_pk_init(&ctx.acct_pk);
		if (mbedtls_pk_setup(&ctx.acct_pk, mbedtls_pk_info_from_type(MBEDTLS_PK_ECKEY)) != 0 ||
		    mbedtls_ecp_gen_key(MBEDTLS_ECP_DP_SECP256R1, mbedtls_pk_ec(ctx.acct_pk),
		                        mbedtls_ctr_drbg_random, &ctx.ctr_drbg) != 0 ||
		    mbedtls_pk_write_key_pem(&ctx.acct_pk, acct_pem, sizeof(acct_pem)) != 0 ||
		    atomic_write_file(ACME_ACCT_KEY_PATH, (const char *)acct_pem, strlen((const char *)acct_pem), 0600) != 0) {
			snprintf(err, sizeof(err), "Failed to create ACME account key");
			goto fail;
		}
	}
	if (ec_key_jwk(&ctx.acct_pk, ctx.jwk_json, sizeof(ctx.jwk_json),
	               ctx.thumb_b64, sizeof(ctx.thumb_b64)) != 0) {
		snprintf(err, sizeof(err), "Failed to derive account JWK");
		goto fail;
	}

	/* 1. Fetch Directory */
	const char *dir_url = cfg.staging ? ACME_STAGING_DIR : ACME_PROD_DIR;
	if (http_req("GET", dir_url, NULL, NULL, NULL, NULL, &resp) != 0 || resp.http_code != 200 ||
	    !json_find_string(resp.body, "newNonce", ctx.new_nonce_url, sizeof(ctx.new_nonce_url)) ||
	    !json_find_string(resp.body, "newAccount", ctx.new_acct_url, sizeof(ctx.new_acct_url)) ||
	    !json_find_string(resp.body, "newOrder", ctx.new_order_url, sizeof(ctx.new_order_url))) {
		snprintf(err, sizeof(err), "Failed to fetch ACME directory");
		http_resp_free(&resp);
		goto fail;
	}
	http_resp_free(&resp);

	/* 2. newNonce + newAccount */
	write_status_json(ACME_TMP_STAT_PATH, "account", "running", 1, "Registering ACME account", 0, cfg.domain);
	char acct_pay[512];
	if (cfg.email[0]) {
		char e_mail[256];
		json_escape(cfg.email, e_mail, sizeof(e_mail));
		snprintf(acct_pay, sizeof(acct_pay),
		         "{\"termsOfServiceAgreed\":true,\"contact\":[\"mailto:%s\"]}", e_mail);
	} else {
		snprintf(acct_pay, sizeof(acct_pay), "{\"termsOfServiceAgreed\":true}");
	}
	if (acme_signed_post(&ctx, ctx.new_acct_url, acct_pay, 1, &resp, NULL) != 0 ||
	    resp.http_code < 200 || resp.http_code >= 300 ||
	    !acme_parse_header(resp.headers, "Location", ctx.kid, sizeof(ctx.kid))) {
		snprintf(err, sizeof(err), "ACME newAccount failed (HTTP %ld)", resp.http_code);
		http_resp_free(&resp);
		goto fail;
	}
	http_resp_free(&resp);
	if (strcmp(cfg.kid, ctx.kid) != 0)
		save_config_kid(ctx.kid);

	/* 3. newOrder */
	write_status_json(ACME_TMP_STAT_PATH, "order", "running", 1, "Creating ACME order", 0, cfg.domain);
	char e_dom[264], ord_pay[512], ord_url[512] = "", authz_url[512] = "";
	json_escape(cfg.domain, e_dom, sizeof(e_dom));
	snprintf(ord_pay, sizeof(ord_pay),
	         "{\"identifiers\":[{\"type\":\"dns\",\"value\":\"%s\"}]}", e_dom);
	if (acme_signed_post(&ctx, ctx.new_order_url, ord_pay, 0, &resp, NULL) != 0 ||
	    resp.http_code < 200 || resp.http_code >= 300) {
		snprintf(err, sizeof(err), "ACME newOrder failed (HTTP %ld)", resp.http_code);
		http_resp_free(&resp);
		goto fail;
	}
	acme_parse_header(resp.headers, "Location", ord_url, sizeof(ord_url));
	char fin_url[512] = "";
	json_find_string(resp.body, "finalize", fin_url, sizeof(fin_url));
	json_find_first_array_str(resp.body, "authorizations", authz_url, sizeof(authz_url));
	http_resp_free(&resp);
	if (!ord_url[0] || !fin_url[0] || !authz_url[0]) {
		snprintf(err, sizeof(err), "Incomplete newOrder response");
		goto fail;
	}

	/* 4. Fetch Authz + DNS-01 Challenge */
	if (acme_signed_post(&ctx, authz_url, "", 0, &resp, NULL) != 0 || resp.http_code != 200) {
		snprintf(err, sizeof(err), "Failed fetching ACME authorization (HTTP %ld)", resp.http_code);
		http_resp_free(&resp);
		goto fail;
	}
	char astatus[32] = "", ch_url[512] = "", ch_tok[256] = "";
	json_find_string(resp.body, "status", astatus, sizeof(astatus));
	if (strcmp(astatus, "valid") != 0) {
		if (!json_find_dns01_challenge(resp.body, ch_url, sizeof(ch_url), ch_tok, sizeof(ch_tok))) {
			http_resp_free(&resp);
			snprintf(err, sizeof(err), "No dns-01 challenge offered by CA");
			goto fail;
		}
		http_resp_free(&resp);

		char key_auth[384], txt_b64[64];
		uint8_t digest[32];
		snprintf(key_auth, sizeof(key_auth), "%s.%s", ch_tok, ctx.thumb_b64);
		mbedtls_sha256((const uint8_t *)key_auth, strlen(key_auth), digest, 0);
		b64url_encode(digest, 32, txt_b64, sizeof(txt_b64));

		write_status_json(ACME_TMP_STAT_PATH, "dns_present", "running", 1,
		                  "Publishing DNS-01 TXT challenge record", 0, cfg.domain);
		if (dns_dispatch(&cfg, 1, txt_b64, &dns_st, err, sizeof(err)) != 0)
			goto fail;

		write_status_json(ACME_TMP_STAT_PATH, "dns_wait", "running", 1,
		                  "Waiting for DNS TXT propagation", 0, cfg.domain);
		for (int s = 0; s < cfg.propagation_sec && !g_got_signal; s++)
			sleep(1);
		if (g_got_signal) {
			snprintf(err, sizeof(err), "Interrupted by signal");
			goto fail;
		}

		write_status_json(ACME_TMP_STAT_PATH, "challenge", "running", 1,
		                  "Triggering ACME DNS-01 validation", 0, cfg.domain);
		if (acme_signed_post(&ctx, ch_url, "{}", 0, &resp, NULL) != 0 ||
		    resp.http_code < 200 || resp.http_code >= 300) {
			snprintf(err, sizeof(err), "Challenge trigger failed (HTTP %ld)", resp.http_code);
			http_resp_free(&resp);
			goto fail;
		}
		http_resp_free(&resp);

		/* Poll authorization up to 60s */
		int valid = 0;
		for (int i = 0; i < 15 && !g_got_signal; i++) {
			sleep(4);
			if (acme_signed_post(&ctx, authz_url, "", 0, &resp, NULL) == 0 && resp.http_code == 200) {
				json_find_string(resp.body, "status", astatus, sizeof(astatus));
				if (strcmp(astatus, "valid") == 0) {
					http_resp_free(&resp);
					valid = 1;
					break;
				}
				if (strcmp(astatus, "invalid") == 0) {
					char detail[160] = "";
					json_find_string_any(resp.body, "detail", detail, sizeof(detail));
					http_resp_free(&resp);
					snprintf(err, sizeof(err), "DNS-01 validation invalid%s%s",
					         detail[0] ? ": " : "", detail);
					goto fail;
				}
			}
			http_resp_free(&resp);
		}
		if (!valid) {
			snprintf(err, sizeof(err), "Timed out waiting for DNS-01 validation");
			goto fail;
		}
	} else {
		http_resp_free(&resp);
	}

	/* Clean up TXT record as soon as validation succeeds */
	if (dns_st.active)
		dns_dispatch(&cfg, 0, NULL, &dns_st, err, sizeof(err));

	/* 5. Generate domain key + CSR & Finalize order */
	write_status_json(ACME_TMP_STAT_PATH, "finalize", "running", 1,
	                  "Generating ECDSA P-256 key & CSR", 0, cfg.domain);
	char dom_key_pem[2048], csr_b64[4096], fin_pay[4200];
	uint8_t dom_pub[100];
	size_t dom_pub_len = 0;
	if (generate_domain_key_and_csr(&ctx, cfg.domain, dom_key_pem, sizeof(dom_key_pem),
	                                csr_b64, sizeof(csr_b64),
	                                dom_pub, sizeof(dom_pub), &dom_pub_len) != 0) {
		snprintf(err, sizeof(err), "Failed generating domain key/CSR");
		goto fail;
	}
	snprintf(fin_pay, sizeof(fin_pay), "{\"csr\":\"%s\"}", csr_b64);
	if (acme_signed_post(&ctx, fin_url, fin_pay, 0, &resp, NULL) != 0 ||
	    resp.http_code < 200 || resp.http_code >= 300) {
		snprintf(err, sizeof(err), "Order finalize failed (HTTP %ld)", resp.http_code);
		http_resp_free(&resp);
		goto fail;
	}

	char cert_url[512] = "", ostatus[32] = "";
	json_find_string(resp.body, "status", ostatus, sizeof(ostatus));
	json_find_string(resp.body, "certificate", cert_url, sizeof(cert_url));
	http_resp_free(&resp);

	for (int i = 0; i < 12 && !cert_url[0] && !g_got_signal; i++) {
		if (strcmp(ostatus, "invalid") == 0) {
			snprintf(err, sizeof(err), "ACME order marked invalid during finalize");
			goto fail;
		}
		sleep(3);
		if (acme_signed_post(&ctx, ord_url, "", 0, &resp, NULL) == 0 && resp.http_code == 200) {
			json_find_string(resp.body, "status", ostatus, sizeof(ostatus));
			json_find_string(resp.body, "certificate", cert_url, sizeof(cert_url));
		}
		http_resp_free(&resp);
	}
	if (!cert_url[0]) {
		snprintf(err, sizeof(err), "ACME order completed without certificate URL");
		goto fail;
	}

	/* 6. Download Certificate Chain + Verify via mbedTLS before touching /etc/uhttpd.{crt,key} */
	write_status_json(ACME_TMP_STAT_PATH, "install", "running", 1,
	                  "Downloading & verifying certificate chain", 0, cfg.domain);
	if (acme_signed_post(&ctx, cert_url, "", 0, &resp, "Accept: application/pem-certificate-chain") != 0 ||
	    resp.http_code != 200 || !resp.body || !strstr(resp.body, "-----BEGIN CERTIFICATE-----")) {
		snprintf(err, sizeof(err), "Certificate download failed (HTTP %ld)", resp.http_code);
		http_resp_free(&resp);
		goto fail;
	}

	size_t cert_len = strlen(resp.body);
	int pair_rc = acme_check_cert_key_pair(resp.body, cert_len, dom_pub, dom_pub_len);
	if (pair_rc == -1) {
		http_resp_free(&resp);
		snprintf(err, sizeof(err), "Downloaded PEM failed X.509 verification");
		goto fail;
	}
	if (pair_rc != 0) {
		http_resp_free(&resp);
		snprintf(err, sizeof(err), "Issued certificate does not match the generated domain key");
		goto fail;
	}

	/* Crash-safe install of the verified pair + uhttpd reload */
	if (install_cert_pair(dom_key_pem, strlen(dom_key_pem), resp.body, cert_len) != 0) {
		http_resp_free(&resp);
		snprintf(err, sizeof(err), "Failed writing /etc/uhttpd.{crt,key}");
		goto fail;
	}
	http_resp_free(&resp);

	inspect_cert_file(UHTTPD_CERT_PATH, &ci);
	write_status_json(ACME_LAST_STAT_PATH, "installed", "issued", 1,
	                  "Certificate issued and installed", ci.days_left, cfg.domain);
	write_status_json(ACME_TMP_STAT_PATH, "installed", "issued", 1,
	                  "Certificate issued and installed", ci.days_left, cfg.domain);
	unlink("/tmp/i29_slow.json");
	if (system("PATH=/usr/sbin:/usr/bin:/sbin:/bin /etc/init.d/uhttpd reload >/dev/null 2>&1") != 0) {
		/* non-fatal; cert is written */
	}
	printf("{\"ok\":true,\"action\":\"issued\",\"days_left\":%d}\n", ci.days_left);
	rc = 0;
	goto cleanup;

fail:
	if (dns_st.active) {
		char ign[64];
		dns_dispatch(&cfg, 0, NULL, &dns_st, ign, sizeof(ign));
	}
	write_status_json(ACME_LAST_STAT_PATH, "error", "failed", 0, err, 0, cfg.domain);
	write_status_json(ACME_TMP_STAT_PATH, "error", "failed", 0, err, 0, cfg.domain);
	{
		char eerr[320];
		json_escape(err, eerr, sizeof(eerr));
		printf("{\"ok\":false,\"error\":\"%s\"}\n", eerr);
	}

cleanup:
	release_pid_lock();
	mbedtls_pk_free(&ctx.acct_pk);
	mbedtls_ctr_drbg_free(&ctx.ctr_drbg);
	mbedtls_entropy_free(&ctx.entropy);
	return rc;
}

int main(int argc, char **argv)
{
	const char *cmd = (argc >= 2) ? argv[1] : "";
	int rc;

	signal(SIGINT, on_sig);
	signal(SIGTERM, on_sig);

	if (strcmp(cmd, "version") == 0 || strcmp(cmd, "--version") == 0) {
		printf("{\"ok\":true,\"version\":\"%s\"}\n", I29ACME_VERSION);
		return 0;
	}
	if (strcmp(cmd, "cert-info") == 0) {
		const char *path = (argc >= 3) ? argv[2] : UHTTPD_CERT_PATH;
		acme_cert_info_t ci;
		rc = (inspect_cert_file(path, &ci) == 0) ? 0 : 1;
		print_cert_info_json(&ci);
		return rc;
	}
	if (strcmp(cmd, "peer-get") == 0 && argc != 4) {
		printf("{\"_i29acme_error\":\"invalid_request\"}\n");
		return 2;
	}

	if (strcmp(cmd, "peer-get") == 0) {
		rc = cmd_peer_get(argv[2], argv[3]);
	} else if (strcmp(cmd, "self-test") == 0) {
		int staging = (argc >= 3 && strcmp(argv[2], "--staging") == 0) ? 1 : 0;
		rc = cmd_self_test(staging);
	} else if (strcmp(cmd, "issue") == 0) {
		int force = (argc >= 3 && strcmp(argv[2], "--force") == 0) ? 1 : 0;
		rc = cmd_issue_or_renew(force);
	} else if (strcmp(cmd, "renew") == 0) {
		int force = (argc >= 3 && strcmp(argv[2], "--force") == 0) ? 1 : 0;
		rc = cmd_issue_or_renew(force);
	} else {
		fprintf(stderr, "Usage: i29acme <version|cert-info [pem]|peer-get <https-url> <sha256//base64-pin>|self-test [--staging]|issue [--force]|renew [--force]>\n");
		rc = 2;
	}

	return rc;
}

#endif /* !I29ACME_UNIT_TEST */
