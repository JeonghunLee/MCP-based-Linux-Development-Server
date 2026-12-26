// Talks to the UART of a board: board_client PORT MESSAGES [leak|race|crash|heap]
// The board sends every message back. The last argument makes a mistake on purpose, which a test tool must find.
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t arrived = PTHREAD_COND_INITIALIZER;
static char received[4096];
static size_t length;
static int port, finished;
static long shared;  // both threads change it without the lock, only with "race"

static void __attribute__((noinline)) count_without_lock(void)
{
    shared++;
}

static void *reader(void *race)
{
    char data[256];
    while (1) {
        ssize_t count = read(port, data, sizeof(data));  // returns after 100 ms without data
        if (race) count_without_lock();
        pthread_mutex_lock(&lock);
        int end = finished;
        for (ssize_t i = 0; i < count; i++) {
            if (length == sizeof(received) - 1) {  // keep the newer half
                length /= 2;
                memmove(received, received + sizeof(received) - 1 - length, length);
            }
            received[length++] = data[i];
        }
        received[length] = 0;
        pthread_cond_signal(&arrived);
        pthread_mutex_unlock(&lock);
        if (end || count < 0) return NULL;
    }
}

static int comes_back(const char *message)
{
    for (int attempt = 0; attempt < 3; attempt++) {  // a tick of the board can be in the middle of an answer
        if (write(port, message, strlen(message)) < 0) return 0;
        struct timespec until;
        clock_gettime(CLOCK_REALTIME, &until);
        until.tv_sec += 2;
        pthread_mutex_lock(&lock);
        char *found;
        int late = 0;
        while (!(found = strstr(received, message)) && !late) late = pthread_cond_timedwait(&arrived, &lock, &until);
        if (found) received[length = 0] = 0;
        pthread_mutex_unlock(&lock);
        if (found) return 1;
    }
    return 0;
}

static void __attribute__((noinline)) forget_memory(void)
{
    char *volatile text = malloc(1000);
    text[0] = 1;
    text = NULL;
}

static void __attribute__((noinline)) use_memory(void)
{
    char *volatile text = malloc(1000000);
    memset(text, 1, 1000000);
    free(text);
}

static int *volatile nowhere;

static void __attribute__((noinline)) crash_client(void)
{
    *nowhere = 1;
}

int main(int count, char **arguments)
{
    if (count < 3) return 2;
    const char *mistake = count > 3 ? arguments[3] : "";
    if ((port = open(arguments[1], O_RDWR | O_NOCTTY)) < 0) {
        perror(arguments[1]);
        return 2;
    }
    struct termios settings = {0};
    tcgetattr(port, &settings);
    cfmakeraw(&settings);
    cfsetspeed(&settings, B115200);
    settings.c_cflag |= CLOCAL | CREAD;
    settings.c_cc[VMIN] = 0;
    settings.c_cc[VTIME] = 1;
    tcsetattr(port, TCSANOW, &settings);
    tcflush(port, TCIOFLUSH);

    pthread_t thread;
    int race = !strcmp(mistake, "race"), wrong = 0, messages = atoi(arguments[2]);
    pthread_create(&thread, NULL, reader, race ? &race : NULL);
    for (int number = 0; number < messages; number++) {
        char message[40];
        snprintf(message, sizeof(message), "<message %04d of the client>\n", number);
        wrong += !comes_back(message);
        if (race) count_without_lock();
    }
    if (!strcmp(mistake, "leak")) forget_memory();
    if (!strcmp(mistake, "heap")) use_memory();
    if (!strcmp(mistake, "crash")) crash_client();
    pthread_mutex_lock(&lock);
    finished = 1;
    pthread_mutex_unlock(&lock);
    pthread_join(thread, NULL);
    close(port);
    printf("%d of %d messages were wrong\n", wrong, messages);
    return wrong != 0;
}
