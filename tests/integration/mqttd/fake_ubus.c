// SPDX-License-Identifier: GPL-2.0-only
/*
 * Fake i29prod and i29pro objects on a real ubusd, for tests/integration/mqttd_it.sh. getFast and haState answer the
 * JSON files of a directory (read again at each call, so the test can change them); haCommand appends its arguments
 * to commands.log and answers {"ok":true}, or {"ok":false,"error":"fail"} when the file "fail" exists.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <libubox/blobmsg_json.h>
#include <libubox/uloop.h>
#include <libubus.h>

static const char *dir;
static struct blob_buf b;

static int reply_file(struct ubus_context *ctx, struct ubus_request_data *req, const char *name)
{
	char p[512];

	snprintf(p, sizeof(p), "%s/%s", dir, name);
	blob_buf_init(&b, 0);
	if (!blobmsg_add_json_from_file(&b, p))
		return UBUS_STATUS_UNKNOWN_ERROR;
	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static int get_fast(struct ubus_context *ctx, struct ubus_object *o, struct ubus_request_data *req,
		    const char *m, struct blob_attr *msg)
{
	(void)o; (void)m; (void)msg;
	return reply_file(ctx, req, "getFast.json");
}

static int ha_state(struct ubus_context *ctx, struct ubus_object *o, struct ubus_request_data *req,
		    const char *m, struct blob_attr *msg)
{
	(void)o; (void)m; (void)msg;
	return reply_file(ctx, req, "haState.json");
}

static int ha_command(struct ubus_context *ctx, struct ubus_object *o, struct ubus_request_data *req,
		      const char *m, struct blob_attr *msg)
{
	char p[512], *s = blobmsg_format_json(msg, true);
	FILE *f;
	bool fail;

	(void)o; (void)m;
	snprintf(p, sizeof(p), "%s/commands.log", dir);
	f = fopen(p, "a");
	if (f) {
		fprintf(f, "%s\n", s ? s : "?");
		fclose(f);
	}
	free(s);
	snprintf(p, sizeof(p), "%s/fail", dir);
	fail = access(p, F_OK) == 0;
	blob_buf_init(&b, 0);
	blobmsg_add_u8(&b, "ok", !fail);
	if (fail)
		blobmsg_add_string(&b, "error", "fail");
	ubus_send_reply(ctx, req, b.head);
	return 0;
}

static const struct ubus_method prod_m[] = { UBUS_METHOD_NOARG("getFast", get_fast) };
static struct ubus_object_type prod_t = UBUS_OBJECT_TYPE("i29prod", prod_m);
static struct ubus_object prod = { .name = "i29prod", .type = &prod_t, .methods = prod_m, .n_methods = 1 };
static const struct ubus_method pro_m[] = { UBUS_METHOD_NOARG("haState", ha_state),
					    UBUS_METHOD_NOARG("haCommand", ha_command) };
static struct ubus_object_type pro_t = UBUS_OBJECT_TYPE("i29pro", pro_m);
static struct ubus_object pro = { .name = "i29pro", .type = &pro_t, .methods = pro_m, .n_methods = 2 };

int main(int argc, char **argv)
{
	struct ubus_context *ctx;

	if (argc != 2)
		return 2;
	dir = argv[1];
	uloop_init();
	ctx = ubus_connect(NULL);
	if (!ctx)
		return 1;
	ubus_add_uloop(ctx);
	if (ubus_add_object(ctx, &prod) || ubus_add_object(ctx, &pro))
		return 1;
	uloop_run();
	return 0;
}
