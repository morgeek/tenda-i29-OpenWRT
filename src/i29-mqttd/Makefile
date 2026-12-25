# SPDX-License-Identifier: GPL-2.0-only
# i29-mqttd: MQTT 5 link to Home Assistant (docs/reference/MQTT_HOME_ASSISTANT_SPEC.md). The OpenWrt package builds it with
# research/kernel-6.12/mqttd/Makefile; this one is for the host (tests) and for a cross compiler given as CC.
CC ?= gcc
STRIP ?= strip
CFLAGS ?= -Os
override CFLAGS += -std=gnu99 -Wall -Wextra -Werror -Wno-unused-result -Wno-format-truncation
LIBS = -lmosquitto -lubus -lubox -lblobmsg_json -luci -ljson-c

# The i29 CPU (MIPS interAptiv) has no MIPS16e (AGENTS.md)
ifneq ($(findstring mips,$(shell $(CC) -dumpmachine 2>/dev/null)),)
override CFLAGS += -EB -march=mips32 -mno-mips16 -msoft-float
endif
# Reads messages from the network as root
override CFLAGS += -fstack-protector-strong
override LDFLAGS += -Wl,-z,relro,-z,now

all: i29-mqttd

i29-mqttd: main.c core.c core.h
	$(CC) $(CFLAGS) $(CPPFLAGS) -o $@ main.c core.c $(LDFLAGS) $(LIBS)
	$(STRIP) --strip-unneeded $@ || true

test_core: test_core.c core.c core.h
	$(CC) $(CFLAGS) $(CPPFLAGS) -fsanitize=address,undefined -g -o $@ test_core.c core.c $(LDFLAGS) -ljson-c

check: test_core
	./test_core

clean:
	rm -f i29-mqttd test_core

.PHONY: all check clean
