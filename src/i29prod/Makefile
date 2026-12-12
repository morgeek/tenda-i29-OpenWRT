CC ?= gcc
STRIP ?= strip
CFLAGS ?= -Os
override CFLAGS += -std=gnu99 -Wall -Wextra -Werror -Wno-unused-result
override LDFLAGS += -lubus -lubox

TARGET = i29prod

all: $(TARGET)

$(TARGET): i29prod.c
	$(CC) $(CFLAGS) $(CPPFLAGS) -o $@ $< $(LDFLAGS)
	$(STRIP) --strip-unneeded $@ || true

clean:
	rm -f $(TARGET)
