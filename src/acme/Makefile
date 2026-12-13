CC ?= gcc
STRIP ?= strip
CFLAGS ?= -Os
override CFLAGS += -std=gnu99 -Wall -Wextra -Werror -ffunction-sections -fdata-sections
override LDFLAGS += -Wl,--gc-sections -lcurl -lmbedx509 -lmbedcrypto

TARGET = i29acme

all: $(TARGET)

$(TARGET): i29acme.c
	$(CC) $(CFLAGS) $(CPPFLAGS) -o $@ $< $(LDFLAGS)
	$(STRIP) --strip-unneeded $@ || true

clean:
	rm -f $(TARGET)
