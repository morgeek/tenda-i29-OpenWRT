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
	return 0;
}
