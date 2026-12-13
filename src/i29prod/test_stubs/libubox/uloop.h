#ifndef TEST_STUB_ULOOP_H
#define TEST_STUB_ULOOP_H

struct uloop_timeout;
typedef void (*uloop_timeout_handler)(struct uloop_timeout *t);

struct uloop_timeout {
	uloop_timeout_handler cb;
};

static inline int uloop_init(void) { return 0; }
static inline void uloop_run(void) {}
static inline void uloop_done(void) {}
static inline void uloop_end(void) {}
static inline int uloop_timeout_set(struct uloop_timeout *t, int msecs) { (void)t; (void)msecs; return 0; }

#endif
