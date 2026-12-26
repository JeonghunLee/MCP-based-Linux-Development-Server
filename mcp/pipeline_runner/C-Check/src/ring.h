// Ring buffer for one writer and one reader, for example an interrupt of a UART and the main program.
#ifndef RING_H
#define RING_H

#include <pthread.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define RING_SIZE 64

struct ring {
    uint8_t data[RING_SIZE];
    size_t first, count;
    pthread_mutex_t lock;
};

void ring_init(struct ring *ring);
bool ring_put(struct ring *ring, uint8_t byte);  // false: full
bool ring_get(struct ring *ring, uint8_t *byte); // false: empty

#endif
