CC ?= gcc
CFLAGS ?= -std=gnu11 -Wall -Wextra -O2
all: test_rc test_cb
test_rc: test_rc.c ../common/rc_protocol.c ../common/rc_logic.c
	$(CC) $(CFLAGS) -o $@ $^ -lm
test_cb: test_cb.c ../common/rc_protocol.c ../common/rc_logic.c ../common/rc_cb.c ../common/rc_afsk.c
	$(CC) $(CFLAGS) -o $@ $^ -lm
clean:
	rm -f test_rc test_cb
