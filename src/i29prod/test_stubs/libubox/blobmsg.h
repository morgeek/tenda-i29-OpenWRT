#ifndef TEST_STUB_BLOBMSG_H
#define TEST_STUB_BLOBMSG_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum {
	BLOBMSG_TYPE_UNSPEC,
	BLOBMSG_TYPE_ARRAY,
	BLOBMSG_TYPE_TABLE,
	BLOBMSG_TYPE_STRING,
	BLOBMSG_TYPE_INT64,
	BLOBMSG_TYPE_INT32,
	BLOBMSG_TYPE_INT16,
	BLOBMSG_TYPE_INT8,
	BLOBMSG_TYPE_DOUBLE = BLOBMSG_TYPE_INT64,
};

struct blob_attr {
	uint32_t id_len;
};

struct blob_buf {
	struct blob_attr *head;
};

struct blobmsg_policy {
	const char *name;
	int type;
};

static inline int blob_buf_init(struct blob_buf *buf, int id)
{
	(void)id;
	static struct blob_attr dummy;
	buf->head = &dummy;
	return 0;
}
static inline void blob_buf_free(struct blob_buf *buf) { (void)buf; }
static inline void *blobmsg_data(const struct blob_attr *attr) { return (void *)attr; }
static inline size_t blobmsg_data_len(const struct blob_attr *attr) { (void)attr; return 0; }
static inline int blobmsg_parse(const struct blobmsg_policy *pol, int max, struct blob_attr **tb, void *data, int len)
{
	(void)pol; (void)max; (void)tb; (void)data; (void)len;
	return 0;
}
static inline char *blobmsg_get_string(struct blob_attr *attr) { (void)attr; return (char *)""; }
static inline uint32_t blobmsg_get_u32(const struct blob_attr *attr) { (void)attr; return 0; }
static inline void *blobmsg_open_table(struct blob_buf *buf, const char *name) { (void)buf; (void)name; return (void *)1; }
static inline void blobmsg_close_table(struct blob_buf *buf, void *c) { (void)buf; (void)c; }
static inline void *blobmsg_open_array(struct blob_buf *buf, const char *name) { (void)buf; (void)name; return (void *)1; }
static inline void blobmsg_close_array(struct blob_buf *buf, void *c) { (void)buf; (void)c; }
static inline int blobmsg_add_string(struct blob_buf *buf, const char *n, const char *v) { (void)buf; (void)n; (void)v; return 0; }
static inline int blobmsg_add_u32(struct blob_buf *buf, const char *n, uint32_t v) { (void)buf; (void)n; (void)v; return 0; }
static inline int blobmsg_add_u64(struct blob_buf *buf, const char *n, uint64_t v) { (void)buf; (void)n; (void)v; return 0; }
static inline int blobmsg_add_u8(struct blob_buf *buf, const char *n, uint8_t v) { (void)buf; (void)n; (void)v; return 0; }
static inline int blobmsg_add_double(struct blob_buf *buf, const char *n, double v) { (void)buf; (void)n; (void)v; return 0; }

#endif
