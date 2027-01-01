CC ?= gcc
STRIP ?= strip
CFLAGS ?= -Os
override CFLAGS += -std=gnu99 -Wall -Wextra -Werror -ffunction-sections -fdata-sections
override LDFLAGS += -Wl,--gc-sections -lmbedtls -lmbedx509 -lmbedcrypto

# The i29 CPU (MIPS interAptiv) has no MIPS16e: enforce the ABI whenever the compiler
# targets MIPS, even if the caller forgets it in CFLAGS (see AGENTS.md).
ifneq ($(findstring mips,$(shell $(CC) -dumpmachine 2>/dev/null)),)
override CFLAGS += -EB -march=mips32 -mno-mips16 -msoft-float
endif

# Runs as root and parses CA/DNS-provider responses: basic exploit mitigations.
override CFLAGS += -fstack-protector-strong
override LDFLAGS += -Wl,-z,relro,-z,now

TARGET = i29acme

all: $(TARGET)

$(TARGET): i29acme.c
	$(CC) $(CFLAGS) $(CPPFLAGS) -o $@ $< $(LDFLAGS)
	$(STRIP) --strip-unneeded $@ || true

clean:
	rm -f $(TARGET)
