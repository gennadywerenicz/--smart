CC ?= gcc
CFLAGS ?= -std=c11 -Wall -Wextra -O2
test_rc: test_rc.c ../common/rc_protocol.c ../common/rc_logic.c
	$(CC) $(CFLAGS) -o $@ $^ -lm
clean:
	rm -f test_rc
