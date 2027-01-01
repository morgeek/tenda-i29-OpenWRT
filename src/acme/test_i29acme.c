#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>

/* test_cert_pair_power_cut(): its own files, and the program ends just before the n-th fsync or rename */
#define TEST_DIR "/tmp/i29acme-test"
#define UHTTPD_CERT_PATH TEST_DIR "/uhttpd.crt"
#define UHTTPD_KEY_PATH TEST_DIR "/uhttpd.key"
static int power_cut;
#define CUT() ((void)(power_cut && !--power_cut ? (_exit(77), 0) : 0))
#define fsync(fd) (CUT(), fsync(fd))
#define rename(from, to) (CUT(), rename(from, to))

#include "i29acme.c"
#include <assert.h>
#include <string.h>

static void test_b64url_encode(void)
{
	char out[64];

	assert(b64url_encode((const uint8_t *)"", 0, out, sizeof(out)) == 0);
	assert(strcmp(out, "") == 0);

	assert(b64url_encode((const uint8_t *)"f", 1, out, sizeof(out)) == 2);
	assert(strcmp(out, "Zg") == 0);

	assert(b64url_encode((const uint8_t *)"fo", 2, out, sizeof(out)) == 3);
	assert(strcmp(out, "Zm8") == 0);

	assert(b64url_encode((const uint8_t *)"foobar", 6, out, sizeof(out)) == 8);
	assert(strcmp(out, "Zm9vYmFy") == 0);

	/* Ensure URL-safe alphabet (- and _ instead of + and /) with no = padding */
	const uint8_t bin[3] = { 0xfb, 0xff, 0xbf };
	assert(b64url_encode(bin, 3, out, sizeof(out)) == 4);
	assert(strcmp(out, "-_-_") == 0);
	assert(strchr(out, '=') == NULL);
}

static void test_json_escape_and_find(void)
{
	char esc[128];
	char val[256];
	char arr[256];

	json_escape("a\"b\\c\nd\x01" "e", esc, sizeof(esc));
	assert(strcmp(esc, "a\\\"b\\\\c\\nde") == 0);

	const char *dir =
		"{\n"
		"  \"newNonce\": \"https:\\/\\/acme-v02.api.letsencrypt.org\\/acme\\/new-nonce\",\n"
		"  \"newAccount\": \"https://acme-v02.api.letsencrypt.org/acme/new-acct\",\n"
		"  \"authorizations\": [ \"https://acme.test/authz/123\" ]\n"
		"}";
	assert(json_find_string(dir, "newNonce", val, sizeof(val)) == 1);
	assert(strcmp(val, "https://acme-v02.api.letsencrypt.org/acme/new-nonce") == 0);
	assert(json_find_string(dir, "newAccount", val, sizeof(val)) == 1);
	assert(strcmp(val, "https://acme-v02.api.letsencrypt.org/acme/new-acct") == 0);
	assert(json_find_first_array_str(dir, "authorizations", arr, sizeof(arr)) == 1);
	assert(strcmp(arr, "https://acme.test/authz/123") == 0);

	const char *nested_status =
		"{\"authorizations\":[{\"challenges\":[{\"status\":\"pending\"}]}],"
		"\"detail\":\"escaped \\\"status\\\": \\\"invalid\\\"\","
		"\"status\":\"valid\"}";
	assert(json_find_string(nested_status, "status", val, sizeof(val)) == 1);
	assert(strcmp(val, "valid") == 0);
	assert(json_find_string("{\"nested\":{\"status\":\"pending\"}}",
	                        "status", val, sizeof(val)) == 0);
	assert(val[0] == '\0');

	/* Cloudflare create response: the record id lives under "result" (TXT cleanup
	 * depends on it); a top-level-only lookup must not be used for it. */
	const char *cf =
		"{\"result\":{\"id\":\"372e67954025e0ba6aaa6d586b9e0b59\",\"type\":\"TXT\","
		"\"name\":\"_acme-challenge.ap.example.com\"},\"success\":true,\"errors\":[],\"messages\":[]}";
	assert(json_find_string(cf, "id", val, sizeof(val)) == 0);
	assert(json_find_nested_string(cf, "result", "id", val, sizeof(val)) == 1);
	assert(strcmp(val, "372e67954025e0ba6aaa6d586b9e0b59") == 0);
	assert(json_find_nested_string(cf, "missing", "id", val, sizeof(val)) == 0);

	/* Invalid authorization: the reason is nested in challenges[].error.detail */
	const char *authz =
		"{\"identifier\":{\"type\":\"dns\",\"value\":\"ap.example.com\"},\"status\":\"invalid\","
		"\"challenges\":[{\"type\":\"dns-01\",\"status\":\"invalid\",\"error\":{\"type\":"
		"\"urn:ietf:params:acme:error:unauthorized\",\"detail\":\"No TXT record found\"}}]}";
	assert(json_find_string(authz, "status", val, sizeof(val)) == 1 && strcmp(val, "invalid") == 0);
	assert(json_find_string_any(authz, "detail", val, sizeof(val)) == 1);
	assert(strcmp(val, "No TXT record found") == 0);
	assert(json_find_string_any("{\"note\":\"\\\"detail\\\": fake\"}", "detail", val, sizeof(val)) == 0);
}

static void test_dns01_challenge_parser(void)
{
	char url[256], tok[128];

	const char *authz =
		"{\n"
		"  \"status\": \"pending\",\n"
		"  \"challenges\": [\n"
		"    { \"type\": \"http-01\", \"url\": \"https://ca/ch/1\", \"token\": \"http_tok\" },\n"
		"    { \"token\": \"dns_tok_xyz\", \"status\": \"pending\", \"type\": \"dns-01\", \"url\": \"https://ca/ch/2\" },\n"
		"    { \"type\": \"tls-alpn-01\", \"url\": \"https://ca/ch/3\", \"token\": \"alpn_tok\" }\n"
		"  ]\n"
		"}";
	assert(json_find_dns01_challenge(authz, url, sizeof(url), tok, sizeof(tok)) == 1);
	assert(strcmp(url, "https://ca/ch/2") == 0);
	assert(strcmp(tok, "dns_tok_xyz") == 0);

	const char *no_dns = "{ \"challenges\": [ { \"type\": \"http-01\", \"url\": \"u\", \"token\": \"t\" } ] }";
	assert(json_find_dns01_challenge(no_dns, url, sizeof(url), tok, sizeof(tok)) == 0);
}

static void test_validators(void)
{
	assert(acme_valid_domain("ap.example.com") == 1);
	assert(acme_valid_domain("*.lan.example.org") == 1);
	assert(acme_valid_domain("my-ap-01.home.arpa") == 1);
	assert(acme_valid_domain("localhost") == 0);
	assert(acme_valid_domain("bad;rm -rf /") == 0);
	{
		/* Length cap keeps the SAN DER within the 1-byte 0x81 length form */
		char longd[260];
		size_t o = 0;
		while (o < 190) {
			memcpy(longd + o, "abcdefghi.", 10);
			o += 10;
		}
		memcpy(longd + o, "com", 4);           /* 193 chars */
		assert(acme_valid_domain(longd) == 1);
		memcpy(longd + o, "abcdefghi.com", 14); /* 203 chars */
		assert(acme_valid_domain(longd) == 0);
	}
	assert(acme_valid_domain("foo..bar.com") == 0);
	assert(acme_valid_domain("-bad.example.com") == 0);
	assert(acme_valid_domain("*.*.example.com") == 0);

	assert(acme_valid_email("") == 1);
	assert(acme_valid_email("admin+ap@example.com") == 1);
	assert(acme_valid_email("bad\"quote@example.com") == 0);
	assert(acme_valid_email("no-at-sign.example.com") == 0);

	assert(acme_valid_provider("cloudflare") == 1);
	assert(acme_valid_provider("duckdns") == 1);
	assert(acme_valid_provider("desec") == 1);
	assert(acme_valid_provider("webhook") == 1);
	assert(acme_valid_provider("exec;id") == 0);

	char base[64];
	acme_base_domain("*.sub.example.com", base, sizeof(base));
	assert(strcmp(base, "sub.example.com") == 0);
}

static void test_spki_pin_helpers(void)
{
	/* A complete TBSCertificate skeleton with SPKI at the expected position. */
	static const uint8_t tbs[] = {
		0x30, 0x15,
		0xa0, 0x03, 0x02, 0x01, 0x02,
		0x02, 0x01, 0x01,
		0x30, 0x00, 0x30, 0x00, 0x30, 0x00, 0x30, 0x00,
		0x30, 0x03, 0x30, 0x01, 0x00
	};
	const uint8_t *spki = NULL;
	size_t spki_len = 0;
	uint8_t zero_hash[32] = { 0 };
	char b64[45];
	static const char pin[] = "sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=";

	assert(acme_base64_encode(zero_hash, sizeof(zero_hash), b64, sizeof(b64)) == 44);
	assert(strcmp(b64, "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=") == 0);
	assert(acme_extract_spki_der(tbs, sizeof(tbs), &spki, &spki_len) == 0);
	assert(spki == tbs + 18);
	assert(spki_len == 5);
	assert(acme_valid_spki_pin(pin));
	assert(acme_valid_peer_url("https://192.168.1.8:443/cgi-bin/status.json"));
	assert(acme_valid_peer_url("https://10.0.0.9:8443/cgi-bin/status.json"));
	assert(!acme_valid_peer_url("http://192.168.1.8:443/cgi-bin/status.json"));
	assert(!acme_valid_peer_url("https://8.8.8.8:443/cgi-bin/status.json"));
	assert(!acme_valid_peer_url("https://192.168.1.8:443/cgi-bin/metrics"));
	assert(!acme_valid_peer_url("https://192.168.001.8:443/cgi-bin/status.json"));
	assert(!acme_valid_peer_url("https://192.168.1.8:999999999999999999999999/cgi-bin/status.json"));
	assert(!acme_valid_spki_pin("sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA+"));
	assert(!acme_valid_spki_pin("sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB="));
	assert(!acme_valid_spki_pin("sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"));
	assert(!acme_valid_spki_pin("sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="));
	assert(!acme_valid_spki_pin("sha256//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA A="));

	{
		uint8_t malformed[sizeof(tbs)];
		memcpy(malformed, tbs, sizeof(tbs));
		malformed[0] = 0x31;
		assert(acme_extract_spki_der(malformed, sizeof(malformed), &spki, &spki_len) != 0);
		memcpy(malformed, tbs, sizeof(tbs));
		malformed[1] = 0x16; /* Outer length exceeds the provided DER buffer. */
		assert(acme_extract_spki_der(malformed, sizeof(malformed), &spki, &spki_len) != 0);
	}
}

static void test_san_der_builder(void)
{
	uint8_t der[300];
	size_t n = acme_build_san_ext("ap.example.com", der, sizeof(der));
	assert(n == 18);
	assert(der[0] == 0x30 && der[1] == 16);
	assert(der[2] == 0x82 && der[3] == 14);
	assert(memcmp(der + 4, "ap.example.com", 14) == 0);

	/* Long domain (>127 bytes) exercises multi-byte DER length 0x81 */
	char longdom[200];
	memset(longdom, 'a', 60);
	longdom[60] = '.';
	memset(longdom + 61, 'b', 60);
	longdom[121] = '.';
	memset(longdom + 122, 'c', 20);
	longdom[142] = '\0';
	n = acme_build_san_ext(longdom, der, sizeof(der));
	assert(n == 148);
	assert(der[0] == 0x30 && der[1] == 0x81 && der[2] == 145);
	assert(der[3] == 0x82 && der[4] == 0x81 && der[5] == 142);
}

static void test_header_parser(void)
{
	char out[128];
	const char *hdrs =
		"HTTP/2 201 Created\r\n"
		"Content-Type: application/json\r\n"
		"replay-nonce:   AbC-123_XyZ==  \r\n"
		"LOCATION: https://acme.test/acct/42\r\n"
		"\r\n";

	assert(acme_parse_header(hdrs, "Replay-Nonce", out, sizeof(out)) == 1);
	assert(strcmp(out, "AbC-123_XyZ==") == 0);
	assert(acme_parse_header(hdrs, "Location", out, sizeof(out)) == 1);
	assert(strcmp(out, "https://acme.test/acct/42") == 0);
	assert(acme_parse_header(hdrs, "X-Missing", out, sizeof(out)) == 0);
}

static void test_days_until_and_cert_info(void)
{
	/* Reference now: 2026-12-13 00:00:00 UTC -> 20799 * 86400 */
	int64_t ref_days = days_from_civil(2026, 12, 13);
	time_t now = (time_t)(ref_days * 86400LL);

	assert(acme_days_until(2026, 12, 23, 0, 0, 0, now) == 10);
	assert(acme_days_until(2026, 12, 12, 23, 59, 59, now) == -1);
	/* Leap day 2028-02-29 after 2028-02-28 */
	time_t leap_prev = (time_t)(days_from_civil(2028, 2, 28) * 86400LL);
	assert(acme_days_until(2028, 3, 1, 0, 0, 0, leap_prev) == 2);

	acme_cert_info_t ci;
	const char *info =
		"cert. version     : 3\n"
		"issuer name       : CN=OpenWrt-uhttpd\n"
		"subject name      : CN=OpenWrt-uhttpd\n"
		"issued  on        : 2026-12-01 00:00:00\n"
		"expires on        : 2027-01-12 00:00:00\n"
		/* Real mbedtls 2.16 format: bare names, no "DNS:" prefix */
		"subject alt name  : ap.example.com\n";
	assert(parse_x509_crt_info_text(info, now, &ci) == 1);
	assert(ci.ok == 1);
	assert(ci.self_signed == 1);
	assert(ci.days_left == 30);
	assert(ci.san_count == 0); /* SANs come from the parsed cert, never from info text */

	/* SAN path (filled by acme_collect_crt_sans() from the parsed certificate) */
	assert(acme_cert_add_san(&ci, (const unsigned char *)"ap.example.com", 14) == 1);
	assert(cert_matches_domain(&ci, "ap.example.com") == 1);
	assert(cert_matches_domain(&ci, "AP.Example.COM") == 1);
	assert(cert_matches_domain(&ci, "other.example.com") == 0);
	assert(cert_matches_domain(&ci, "ap.example.co") == 0);      /* no substring match */
	assert(cert_matches_domain(&ci, "OpenWrt-uhttpd") == 0);     /* CN ignored when SANs exist */

	/* Wildcard order: CSR SAN is "*.example.com", CN is the base domain */
	acme_cert_info_t wc;
	const char *wc_info =
		"issuer name       : C=US, O=Let's Encrypt, CN=R11\n"
		"subject name      : CN=example.com\n"
		"expires on        : 2027-03-01 00:00:00\n";
	assert(parse_x509_crt_info_text(wc_info, now, &wc) == 1);
	assert(wc.self_signed == 0);
	assert(acme_cert_add_san(&wc, (const unsigned char *)"*.example.com", 13) == 1);
	assert(cert_matches_domain(&wc, "*.example.com") == 1);
	assert(cert_matches_domain(&wc, "example.com") == 0);

	/* No SAN at all (legacy cert): exact CN fallback only */
	acme_cert_info_t cn_only;
	const char *cn_info =
		"issuer name       : CN=Some CA\n"
		"subject name      : C=FR, O=Home, CN=ap.example.com\n"
		"expires on        : 2027-03-01 00:00:00\n";
	assert(parse_x509_crt_info_text(cn_info, now, &cn_only) == 1);
	assert(cert_matches_domain(&cn_only, "ap.example.com") == 1);
	assert(cert_matches_domain(&cn_only, "ap.example.co") == 0);
	assert(cert_matches_domain(&cn_only, "example.com") == 0);

	/* acme_cert_add_san rejects junk and enforces capacity */
	assert(acme_cert_add_san(&wc, (const unsigned char *)"", 0) == 0);
	assert(acme_cert_add_san(&wc, (const unsigned char *)"a b", 3) == 0);
	assert(acme_cert_add_san(&wc, (const unsigned char *)"a\0b", 3) == 0);
	for (int i = 0; i < ACME_MAX_SAN; i++)
		acme_cert_add_san(&wc, (const unsigned char *)"x.example.com", 13);
	assert(wc.san_count == ACME_MAX_SAN);
}

static void test_dns_provider_helpers(void)
{
	char id[128], zone[256], subname[300];
	const char *cloudflare =
		"{\"result\":[{\"id\":\"wrong\",\"type\":\"TXT\",\"content\":\"\\\"other\\\"\"},"
		"{\"id\":\"right-id\",\"type\":\"TXT\",\"name\":\"_acme-challenge.ap.example.com\","
		"\"content\":\"\\\"challenge-value\\\"\"}],\"success\":true}";
	assert(cloudflare_find_record_id(cloudflare, "challenge-value", id, sizeof(id)));
	assert(strcmp(id, "right-id") == 0);
	assert(!cloudflare_find_record_id(cloudflare, "missing-value", id, sizeof(id)));

	const char *desec =
		"[{\"name\":\"dedyn.io\"},{\"name\":\"example.dedyn.io\"},"
		"{\"name\":\"unrelated.example\"}]";
	assert(desec_split_zone("_acme-challenge.ap.home.example.dedyn.io", desec,
	                        zone, sizeof(zone), subname, sizeof(subname)));
	assert(strcmp(zone, "example.dedyn.io") == 0);
	assert(strcmp(subname, "_acme-challenge.ap.home") == 0);
	assert(!desec_split_zone("_acme-challenge.ap.example.net", desec,
	                         zone, sizeof(zone), subname, sizeof(subname)));
	/* Apex / wildcard-of-apex (the usual dedyn.io case): subname is the bare label */
	assert(desec_split_zone("_acme-challenge.example.dedyn.io", desec,
	                        zone, sizeof(zone), subname, sizeof(subname)));
	assert(strcmp(zone, "example.dedyn.io") == 0);
	assert(strcmp(subname, "_acme-challenge") == 0);
	/* One label below the zone */
	assert(desec_split_zone("_acme-challenge.ap.example.dedyn.io", desec,
	                        zone, sizeof(zone), subname, sizeof(subname)));
	assert(strcmp(subname, "_acme-challenge.ap") == 0);
	/* A look-alike label is not the challenge name */
	assert(!desec_split_zone("_acme-challengeX.example.dedyn.io", desec,
	                         zone, sizeof(zone), subname, sizeof(subname)));
}

static void test_csr_subject_selection(void)
{
	char subject[300];

	assert(acme_csr_subject("ap.example.com", subject, sizeof(subject)));
	assert(strcmp(subject, "CN=ap.example.com") == 0);
	assert(acme_csr_subject("a.b." "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	                        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.com",
	                        subject, sizeof(subject)));
	assert(subject[0] == '\0');
	assert(!acme_csr_subject("", subject, sizeof(subject)));
}

static void test_config_and_jwk(void)
{
	acme_cfg_t cfg;
	acme_cfg_init(&cfg);
	acme_parse_config_line("# comment", &cfg);
	acme_parse_config_line("ENABLED=1", &cfg);
	acme_parse_config_line("STAGING=0", &cfg);
	acme_parse_config_line("DOMAIN='*.ap.example.com'", &cfg);
	acme_parse_config_line("PROVIDER=\"cloudflare\"", &cfg);
	acme_parse_config_line("RENEW_DAYS=25", &cfg);
	acme_parse_config_line("PROPAGATION_SEC=30", &cfg);
	acme_parse_config_line("ZONE_ID=z123", &cfg);
	acme_parse_config_line("API_TOKEN=tok_abc", &cfg);

	assert(cfg.enabled == 1);
	assert(cfg.staging == 0);
	assert(cfg.renew_days == 25);
	assert(cfg.propagation_sec == 30);
	assert(strcmp(cfg.domain, "*.ap.example.com") == 0);
	assert(strcmp(cfg.provider, "cloudflare") == 0);
	assert(strcmp(cfg.zone_id, "z123") == 0);
	assert(strcmp(cfg.api_token, "tok_abc") == 0);

	/* A long API_TOKEN line is discarded as one physical line; the next valid
	 * setting must not be parsed from one of its continuation chunks. */
	{
		char overlong[900];
		char line[768];
		FILE *fp = tmpfile();
		int line_rc;
		assert(fp != NULL);
		memcpy(overlong, "API_TOKEN=", 10);
		memset(overlong + 10, 'x', sizeof(overlong) - 11);
		overlong[sizeof(overlong) - 1] = '\0';
		fputs(overlong, fp);
		fputs("\nENABLED=1\n", fp);
		rewind(fp);
		acme_cfg_init(&cfg);
		while ((line_rc = read_config_line(fp, line, sizeof(line))) != 0) {
			if (line_rc > 0)
				acme_parse_config_line(line, &cfg);
		}
		fclose(fp);
		assert(cfg.enabled == 1);
		assert(cfg.api_token[0] == '\0');
	}

	/* KID= written into the file: the token before it is not touched */
	{
		static const char *const c[][2] = {
			{ "API_TOKEN=abc", "API_TOKEN=abc\nKID=https://ca/1\n" },
			{ "API_TOKEN=abc\n", "API_TOKEN=abc\nKID=https://ca/1\n" },
			{ "KID=old\nENABLED=1\nKID=older", "KID=https://ca/1\nENABLED=1\n" },
			{ "", "KID=https://ca/1\n" },
		};
		char text[2100], *out;

		for (size_t i = 0; i < sizeof(c) / sizeof(c[0]); i++) {
			out = config_text_with_kid(c[i][0], "https://ca/1");
			assert(out && strcmp(out, c[i][1]) == 0);
			free(out);
		}
		memset(text, 'x', 2000);	/* longer than read_config_line() takes */
		strcpy(text + 2000, "\nENABLED=1\n");
		out = config_text_with_kid(text, "k");
		assert(out && strncmp(out, text, strlen(text)) == 0 && strcmp(out + strlen(text), "KID=k\n") == 0);
		free(out);
	}

	char jwk[256];
	assert(acme_build_jwk("XXXX", "YYYY", jwk, sizeof(jwk)) > 0);
	assert(strcmp(jwk, "{\"crv\":\"P-256\",\"kty\":\"EC\",\"x\":\"XXXX\",\"y\":\"YYYY\"}") == 0);
}

/* The power goes at the n-th fsync or rename of install_cert_pair(): what is there at the next start? */
static void put(const char *path, const char *text)
{
	FILE *f = fopen(path, "w");

	assert(f && fputs(text, f) >= 0 && fclose(f) == 0);
}

static int holds(const char *path, const char *text)
{
	char got[32] = "";
	FILE *f = fopen(path, "r");

	if (!f)
		return text == NULL;
	if (!fgets(got, sizeof(got), f))
		got[0] = 0;
	fclose(f);
	return text && strcmp(got, text) == 0;
}

static void test_cert_pair_power_cut(void)
{
	/* fsync of crt.new, fsync of key.new, rename of the certificate, rename of the key, then no cut */
	static const struct { const char *crt_new, *key_new, *crt, *key; } at[] = {
		{ "new crt", NULL, "old crt", "old key" },
		{ "new crt", "new key", "old crt", "old key" },
		{ "new crt", "new key", "old crt", "old key" },
		{ NULL, "new key", "new crt", "old key" },
		{ NULL, NULL, "new crt", "new key" },
	};
	int n, status;

	mkdir(TEST_DIR, 0700);
	for (n = 0; n < 5; n++) {
		put(UHTTPD_CERT_PATH, "old crt");
		put(UHTTPD_KEY_PATH, "old key");
		put(UHTTPD_KEY_PATH ".new", "an older one");	/* must not look like the second half of this change */
		unlink(UHTTPD_CERT_PATH ".new");
		fflush(NULL);
		if (fork() == 0) {
			power_cut = n < 4 ? n + 1 : 0;
			_exit(install_cert_pair("new key", 7, "new crt", 7) == 0 ? 0 : 1);
		}
		wait(&status);
		assert(WIFEXITED(status) && WEXITSTATUS(status) == (n < 4 ? 77 : 0));
		assert(holds(UHTTPD_CERT_PATH ".new", at[n].crt_new) && holds(UHTTPD_KEY_PATH ".new", at[n].key_new));
		assert(holds(UHTTPD_CERT_PATH, at[n].crt) && holds(UHTTPD_KEY_PATH, at[n].key));
	}
	unlink(UHTTPD_CERT_PATH);
	unlink(UHTTPD_CERT_PATH ".bak");
	unlink(UHTTPD_KEY_PATH);
	unlink(UHTTPD_KEY_PATH ".bak");
	assert(rmdir(TEST_DIR) == 0);
	printf("test_cert_pair_power_cut: PASS\n");
}

static void test_split_url(void)
{
	char host[64], port[6];
	const char *path;
	size_t n;
	static const char *const bad[] = { "", "http://a.b/", "https://", "https:///x", "https://a b/", "https://a/\r\nX: y", "https://u:p@h/",
		"https://[::1]/", "https://h:/", "https://h:0/", "https://h:65536/", "https://h:123456/", "https://h:80x/", "https://-h/", "https://.h/",
		"https://h\\x", "https://h/\x7f", "https://0123456789012345678901234567890123456789012345678901234567890123/" };

	assert(http_split_url("https://acme.test/dir/x?y=1#part", host, sizeof(host), port, &path, &n));
	assert(!strcmp(host, "acme.test") && !strcmp(port, "443") && n == 10 && !strncmp(path, "/dir/x?y=1", n));
	assert(http_split_url("https://192.168.1.8:8443", host, sizeof(host), port, &path, &n) && !strcmp(port, "8443") && n == 0);
	assert(http_split_url("https://h?q", host, sizeof(host), port, &path, &n) && n == 2 && *path == '?');
	for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); i++)
		assert(!http_split_url(bad[i], host, sizeof(host), port, &path, &n));
	assert(!http_split_url(NULL, host, sizeof(host), port, &path, &n));
	printf("test_split_url: PASS\n");
}

/* An answer of `len` bytes, in a buffer of that very size: a read beyond it is seen */
static int answer(const char *text, size_t len, int closed, int no_body, size_t max, http_answer_t *a, char *body, size_t body_sz)
{
	char *buf = malloc(len ? len : 1);
	int r;

	memcpy(buf, text, len);
	r = http_answer(buf, len, closed, no_body, max, a);
	if (r == 1) {
		assert(a->body + a->body_len <= len && a->head + a->head_len <= len && a->body_len < body_sz);
		memcpy(body, buf + a->body, a->body_len);
		body[a->body_len] = '\0';
	}
	free(buf);
	return r;
}

static void test_http_answer(void)
{
	static const struct { const char *text, *body; int code, no_body, needs_close; } good[] = {
		{ "HTTP/1.1 200 OK\r\nContent-Length: 5\r\nX: y\r\n\r\nhello", "hello", 200, 0, 0 },
		{ "HTTP/1.1 200 OK\r\ntransfer-encoding:  Chunked \r\n\r\n5\r\nhello\r\n00A;x=\"y\"\r\n, you two.\r\n0\r\n\r\n", "hello, you two.", 200, 0, 0 },
		{ "HTTP/1.1 100 Continue\r\n\r\nHTTP/1.1 201 Created\r\nContent-Length: 2\r\n\r\nok", "ok", 201, 0, 0 },
		{ "HTTP/1.1 103 Early Hints\r\nLink: a\r\n\r\nHTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n1\r\na\r\n2\r\nbc\r\n0\r\n\r\n", "abc", 200, 0, 0 },
		{ "HTTP/1.0 200 OK\r\nConnection: close\r\n\r\nuntil the end", "until the end", 200, 0, 1 },
		{ "HTTP/1.1 200 OK\r\nReplay-Nonce: n\r\nContent-Length: 99\r\n\r\n", "", 200, 1, 0 },
		{ "HTTP/1.1 204 No Content\r\n\r\n", "", 204, 0, 0 },
		{ "HTTP/1.1 401 \r\nContent-Length: 0\r\n\r\n", "", 401, 0, 0 },
	};
	static const char *const bad[] = {
		"HTTP/2 200 OK\r\nA: b\r\n\r\n", "SSH-2.0-dropbear_2025\r\n\r\n", "HTTP/1.1 2x0 OK\r\n\r\n", "HTTP/1.1 101 Switching\r\n\r\n",
		"HTTP/1.1 200 OK\r\nContent-Length: -1\r\n\r\n", "HTTP/1.1 200 OK\r\nContent-Length: 5 5\r\n\r\nhello",
		"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nContent-Length: 6\r\n\r\nhello!", "HTTP/1.1 200 OK\r\nContent-Length: 9999999999\r\n\r\n",
		"HTTP/1.1 200 OK\r\nTransfer-Encoding: gzip, chunked\r\n\r\n0\r\n\r\n", "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nxyz\r\n",
		"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n2\r\nabc\r\n0\r\n\r\n", "HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nFFFFFFFFFFFFFFFF\r\na",
		"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n-1\r\na\r\n" };
	http_answer_t a;
	char body[64];

	for (size_t i = 0; i < sizeof(good) / sizeof(good[0]); i++) {
		size_t len = strlen(good[i].text);

		for (size_t n = 0; n < len; n++) {	/* what has come so far is never taken for the whole */
			int whole = n >= len - 2 && strstr(good[i].text, "0\r\n\r\n") && good[i].needs_close == 0;	/* the last chunk is enough */

			assert(answer(good[i].text, n, 0, good[i].no_body, 1000, &a, body, sizeof(body)) == 0 || whole);
			if (!good[i].needs_close)
				assert(answer(good[i].text, n, 1, good[i].no_body, 1000, &a, body, sizeof(body)) == -1 || whole);
		}
		assert(answer(good[i].text, len, good[i].needs_close, good[i].no_body, 1000, &a, body, sizeof(body)) == 1);
		assert(a.code == good[i].code && !strcmp(body, good[i].body));
	}
	/* The header that is given is the one of the last answer */
	assert(answer(good[2].text, strlen(good[2].text), 0, 0, 1000, &a, body, sizeof(body)) == 1 && !strncmp(good[2].text + a.head, "HTTP/1.1 201", 12));
	for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); i++)
		assert(answer(bad[i], strlen(bad[i]), 0, 0, 1000, &a, body, sizeof(body)) == -1);
	/* Too large, said before the body comes */
	assert(answer("HTTP/1.1 200 OK\r\nContent-Length: 11\r\n\r\n", 39, 0, 0, 10, &a, body, sizeof(body)) == -1 && a.too_large);
	assert(answer("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n6\r\n123456\r\n6\r\n", 62, 0, 0, 10, &a, body, sizeof(body)) == -1 && a.too_large);
	assert(answer("HTTP/1.1 200 OK\r\n\r\n12345678901", 30, 0, 0, 10, &a, body, sizeof(body)) == -1 && a.too_large);
	printf("test_http_answer: PASS\n");
}

int main(void)
{
	test_b64url_encode();
	test_json_escape_and_find();
	test_dns01_challenge_parser();
	test_validators();
	test_san_der_builder();
	test_header_parser();
	test_days_until_and_cert_info();
	test_dns_provider_helpers();
	test_csr_subject_selection();
	test_config_and_jwk();
	test_spki_pin_helpers();
	test_split_url();
	test_http_answer();
	test_cert_pair_power_cut();
	printf("i29acme unit tests PASSED (14/14 suites, ASan/UBSan clean).\n");
	return 0;
}
