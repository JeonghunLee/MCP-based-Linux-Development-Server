// Tests of the ring buffer. It exits with 1 after the first check that fails.
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>

#include "ring.h"

#define CHECK(what) check(what, #what, __LINE__)
#define BYTES 20000

static void check(bool good, const char *what, int line) {
    if (!good) {
        printf("error: line %d: %s\n", line, what);
        exit(1);
    }
}

static void test_order_and_limits(void) {
    struct ring *ring = malloc(sizeof *ring);
    uint8_t byte;
    ring_init(ring);
    CHECK(!ring_get(ring, &byte));
    for (int round = 0; round < 3; round++) {
        for (int i = 0; i < RING_SIZE; i++)
            CHECK(ring_put(ring, (uint8_t)(i + round)));
        CHECK(!ring_put(ring, 0));
        for (int i = 0; i < RING_SIZE; i++)
            CHECK(ring_get(ring, &byte) && byte == (uint8_t)(i + round));
        CHECK(!ring_get(ring, &byte));
    }
    free(ring);
    puts("order and limits: passed");
}

static void *write_bytes(void *ring) {
    for (int i = 0; i < BYTES; i++)
        while (!ring_put(ring, (uint8_t)i))
            sched_yield();
    return NULL;
}

static void test_two_threads(void) {
    struct ring ring;
    pthread_t writer;
    uint8_t byte;
    ring_init(&ring);
    CHECK(pthread_create(&writer, NULL, write_bytes, &ring) == 0);
    for (int i = 0; i < BYTES; i++) {
        while (!ring_get(&ring, &byte))
            sched_yield();
        CHECK(byte == (uint8_t)i);
    }
    pthread_join(writer, NULL);
    printf("two threads: %d bytes in the right order\n", BYTES);
}

int main(void) {
    test_order_and_limits();
    test_two_threads();
    return 0;
}
