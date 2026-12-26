CFLAGS := -std=c11 -D_DEFAULT_SOURCE -g -O1 -Wall -Wextra -Werror -pthread

.PHONY: all coverage clean
all: build/test_ring

build/test_ring: ring.c test_ring.c ring.h
	mkdir -p build
	$(CC) $(CFLAGS) -o $@ ring.c test_ring.c

coverage:
	mkdir -p build/coverage
	$(CC) $(CFLAGS) -O0 --coverage -o build/coverage/test_ring ring.c test_ring.c
	build/coverage/test_ring
	gcov -n -o build/coverage/test_ring-ring.gcda ring.c

clean:
	rm -rf build
