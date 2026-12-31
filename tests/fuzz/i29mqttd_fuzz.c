// SPDX-License-Identifier: GPL-2.0-only
/*
 * What the core of i29-mqttd reads: messages from the broker, and the snapshots of i29prod and i29pro. One line of the input =
 * one of them: "{..." a snapshot of i29prod, "H{..." the state of the switches, else a command, "topic<TAB>payload".
 */
#include "../../src/i29-mqttd/core.c"
#include <stdlib.h>

#define NEED(c) do { if (!(c)) { fprintf(stderr, "broken rule: %s\n", #c); abort(); } } while (0)

static void pub(void *ctx, const char *topic, const char *payload, bool retain, unsigned expiry)
{
	json_object *o;

	(void)ctx; (void)retain; (void)expiry;
	/* No name of a client or of a network makes a topic, and Home Assistant can read every payload */
	NEED(topic[0] && !strpbrk(topic, "+# \t\"\\"));
	if (!payload[0] || (payload[0] != '{' && payload[0] != '['))
		return;
	o = json_tokener_parse(payload);
	NEED(o);
	json_object_put(o);
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
	static struct mq_cfg c;
	static struct mq_state s;
	json_object *ha = NULL;
	char *copy = malloc(size + 1), *line, *next;
	time_t now = 1700000000;

	if (!copy)
		return 0;
	memcpy(copy, data, size);
	copy[size] = 0;
	mq_cfg_defaults(&c);
	strcpy(c.id, "i29_58d9d5000001");
	strcpy(c.mac, "58:d9:d5:00:00:01");
	c.trackers = TRACK_ALL;
	c.health = true;
	for (int i = 0; i < EV_N; i++)
		c.ev[i] = true;
	for (int i = 0; i < CMD_N; i++)
		c.cmd[i] = i != CMD_REBOOT;
	mq_state_init(&s);

	for (line = copy; line; line = next, now += 5) {
		next = strchr(line, '\n');
		if (next)
			*next++ = 0;
		if (line[0] == '{' || (line[0] == 'H' && line[1] == '{')) {
			json_object *o = json_tokener_parse(line + (line[0] == 'H'));

			if (line[0] == 'H') {
				json_object_put(ha);
				ha = o;
			} else {
				mq_snapshot(&c, &s, o, ha, now, true, pub, NULL);
				mq_info(&c, o, pub, NULL);
				json_object_put(o);
			}
			NEED(s.n_clients >= 0 && s.n_clients <= MQ_MAX_CLIENTS);
		} else {
			char *payload = strchr(line, '\t');
			const char *err = NULL;
			struct mq_action a;

			if (payload)
				*payload++ = 0;
			else
				payload = line + strlen(line);
			mq_resp_topic_ok(&c, line);
			if (mq_command(&c, &s, ha, line, payload, strlen(payload), now, &a, &err))
				NEED(err);
			else
				NEED(a.cmd < CMD_N && c.cmd[a.cmd]);	/* never a command that the owner did not allow */
		}
	}
	mq_discovery(&c, pub, NULL);
	mq_clients_rediscover(&c, &s, pub, NULL);
	mq_remove_all(&c, &s, pub, NULL);
	json_object_put(ha);
	free(copy);
	return 0;
}
