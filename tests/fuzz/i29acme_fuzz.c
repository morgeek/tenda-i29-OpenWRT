#include "../../src/acme/i29acme.c"
#include <stddef.h>
#include <stdint.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
	char out[512];
	acme_cert_info_t cert;

	memset(out, 0, sizeof(out));
	memset(&cert, 0, sizeof(cert));
	if (size == 0)
		return 0;
	{
		char *copy = malloc(size + 1);
		if (!copy)
			return 0;
		memcpy(copy, data, size);
		copy[size] = '\0';
		json_find_string(copy, "status", out, sizeof(out));
		parse_x509_crt_info_text(copy, 1700000000, &cert);
		free(copy);
	}
	{	/* an answer over HTTP, as it comes and then closed: a buffer of its very size */
		http_answer_t ans;
		char host[254], port[6], *copy = malloc(size);
		const char *path;
		size_t n;
		int closed;

		if (!copy)
			return 0;
		for (closed = 0; closed < 2; closed++) {
			memcpy(copy, data, size);
			if (http_answer(copy, size, closed, 0, 4096, &ans) == 1 &&
			    (ans.body + ans.body_len > size || ans.head + ans.head_len > size || ans.body_len > 4096))
				abort();
		}
		free(copy);
		copy = malloc(size + 1);
		if (!copy)
			return 0;
		memcpy(copy, data, size);
		copy[size] = '\0';
		if (http_split_url(copy, host, sizeof(host), port, &path, &n) && strpbrk(copy, "\r\n "))
			abort();
		free(copy);
	}
	return 0;
}
