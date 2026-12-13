#ifndef TEST_STUB_LIBUBUS_H
#define TEST_STUB_LIBUBUS_H

#include <libubox/blobmsg.h>
#include <libubox/uloop.h>

struct ubus_context;
struct ubus_object;
struct ubus_request_data;

typedef int (*ubus_handler_t)(struct ubus_context *ctx, struct ubus_object *obj,
			      struct ubus_request_data *req, const char *method,
			      struct blob_attr *msg);

struct ubus_method {
	const char *name;
	ubus_handler_t handler;
	const struct blobmsg_policy *policy;
	int n_policy;
};

struct ubus_object_type {
	const char *name;
	const struct ubus_method *methods;
	int n_methods;
};

struct ubus_object {
	const char *name;
	struct ubus_object_type *type;
	const struct ubus_method *methods;
	int n_methods;
};

struct ubus_request_data {
	int dummy;
};

struct ubus_context {
	void (*connection_lost)(struct ubus_context *ctx);
};

#define UBUS_METHOD(_name, _handler, _policy) \
	{ .name = (_name), .handler = (_handler), .policy = (_policy), .n_policy = (int)(sizeof(_policy) / sizeof((_policy)[0])) }
#define UBUS_METHOD_NOARG(_name, _handler) \
	{ .name = (_name), .handler = (_handler), .policy = NULL, .n_policy = 0 }
#define UBUS_OBJECT_TYPE(_name, _methods) \
	{ .name = (_name), .methods = (_methods), .n_methods = (int)(sizeof(_methods) / sizeof((_methods)[0])) }

static inline struct ubus_context *ubus_connect(const char *path) { (void)path; return NULL; }
static inline void ubus_free(struct ubus_context *ctx) { (void)ctx; }
static inline int ubus_reconnect(struct ubus_context *ctx, const char *path) { (void)ctx; (void)path; return -1; }
static inline void ubus_add_uloop(struct ubus_context *ctx) { (void)ctx; }
static inline int ubus_add_object(struct ubus_context *ctx, struct ubus_object *obj) { (void)ctx; (void)obj; return 0; }
static inline int ubus_send_reply(struct ubus_context *ctx, struct ubus_request_data *req, struct blob_attr *msg)
{
	(void)ctx; (void)req; (void)msg;
	return 0;
}

#endif
