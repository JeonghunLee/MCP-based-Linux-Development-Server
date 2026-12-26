#include "ring.h"

void ring_init(struct ring *ring) {
    ring->first = ring->count = 0;
    pthread_mutex_init(&ring->lock, NULL);
}

bool ring_put(struct ring *ring, uint8_t byte) {
    pthread_mutex_lock(&ring->lock);
    bool free = ring->count < RING_SIZE;
    if (free)
        ring->data[(ring->first + ring->count++) % RING_SIZE] = byte;
    pthread_mutex_unlock(&ring->lock);
    return free;
}

bool ring_get(struct ring *ring, uint8_t *byte) {
    pthread_mutex_lock(&ring->lock);
    bool used = ring->count > 0;
    if (used) {
        *byte = ring->data[ring->first];
        ring->first = (ring->first + 1) % RING_SIZE;
        ring->count--;
    }
    pthread_mutex_unlock(&ring->lock);
    return used;
}
