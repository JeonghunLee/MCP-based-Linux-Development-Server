// Test firmware for an ESP32: prints "boot" and then "tick <number>" every second, and sends back what it receives.
// "!test <name>" starts one of the tests below: memory, tasks, wifi, radio, crash, or hang.
// The function "busy" works for a quarter of the time of the second processor, so that a profiler can be checked with it.
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "driver/uart.h"
#include "esp_cpu.h"
#include "esp_event.h"
#include "esp_heap_caps.h"
#include "esp_now.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

#define CONSOLE UART_NUM_0
#define PERIOD_MS 200
#define BUSY_MS 50

volatile uint32_t tick_count;    // read through JTAG
volatile uint32_t jtag_test[4];  // written and read back through JTAG; the firmware never uses it
static SemaphoreHandle_t output;  // a tick must not appear in the middle of an echo

// The breakpoint of the tests is here.
void __attribute__((noinline)) tick(void)
{
    tick_count = tick_count + 1;
    printf("tick %lu\n", (unsigned long)tick_count);
    fflush(stdout);
}

static void show_memory(void)
{
    printf("memory free=%lu lowest=%lu largest=%u stack=%u\n", (unsigned long)esp_get_free_heap_size(),
           (unsigned long)esp_get_minimum_free_heap_size(), (unsigned)heap_caps_get_largest_free_block(MALLOC_CAP_8BIT),
           (unsigned)uxTaskGetStackHighWaterMark(NULL));
}

// The share of one processor that each task gets in 2 seconds, in thousandths.
static void show_tasks(void)
{
    enum { MOST = 24 };
    static TaskStatus_t before[MOST], after[MOST];
    UBaseType_t old = uxTaskGetSystemState(before, MOST, NULL);
    int64_t begin = esp_timer_get_time();
    vTaskDelay(pdMS_TO_TICKS(2000));
    UBaseType_t count = uxTaskGetSystemState(after, MOST, NULL);
    int64_t passed = esp_timer_get_time() - begin;
    printf("tasks count=%u", (unsigned)count);
    for (UBaseType_t i = 0; i < count; i++) {
        for (UBaseType_t j = 0; j < old; j++) {
            if (after[i].xHandle != before[j].xHandle) continue;
            uint32_t used = after[i].ulRunTimeCounter - before[j].ulRunTimeCounter;
            char name[configMAX_TASK_NAME_LEN];
            strlcpy(name, after[i].pcTaskName, sizeof(name));
            for (char *letter = name; *letter; letter++) {
                if (*letter == ' ') *letter = '_';
            }
            printf(" %s=%lu", name, (unsigned long)(1000LL * used / passed));
        }
    }
    printf("\n");
}

// Listens for access points. Their names are not shown, and the board joins none of them.
static void scan_wifi(void)
{
    wifi_init_config_t config = WIFI_INIT_CONFIG_DEFAULT();
    config.nvs_enable = 0;
    wifi_scan_config_t scan = {.scan_type = WIFI_SCAN_TYPE_PASSIVE};
    uint16_t count = 0, one = 1;
    wifi_ap_record_t strongest = {0};
    esp_err_t error = esp_event_loop_create_default();
    if (!error) error = esp_wifi_init(&config);
    if (!error) error = esp_wifi_set_mode(WIFI_MODE_STA);
    if (!error) error = esp_wifi_start();
    if (!error) error = esp_wifi_scan_start(&scan, true);
    if (!error) error = esp_wifi_scan_get_ap_num(&count);
    if (!error && count) error = esp_wifi_scan_get_ap_records(&one, &strongest);  // the first one is the strongest
    esp_wifi_stop();
    esp_wifi_deinit();
    esp_event_loop_delete_default();
    printf("wifi error=%d networks=%u strongest=%d\n", error, count, strongest.rssi);
}

// Sends 100 frames to everyone and 100 to an address that nobody has, on channel 1, for a Wi-Fi sniffer.
// The own address is made up as well, so a recording does not show the real one.
static void send_by_radio(void)
{
    static const uint8_t own[6] = {2, 0, 0, 0, 0, 1};
    static const uint8_t receivers[2][6] = {{0xff, 0xff, 0xff, 0xff, 0xff, 0xff}, {2, 0, 0, 0, 0, 2}};
    wifi_init_config_t config = WIFI_INIT_CONFIG_DEFAULT();
    config.nvs_enable = 0;
    int sent = 0;
    esp_err_t error = esp_event_loop_create_default();
    if (!error) error = esp_wifi_init(&config);
    if (!error) error = esp_wifi_set_mode(WIFI_MODE_STA);
    if (!error) error = esp_wifi_set_mac(WIFI_IF_STA, own);
    if (!error) error = esp_wifi_start();
    if (!error) error = esp_wifi_set_channel(1, WIFI_SECOND_CHAN_NONE);
    if (!error) error = esp_now_init();
    for (int index = 0; index < 2 && !error; index++) {
        esp_now_peer_info_t peer = {.channel = 1, .ifidx = WIFI_IF_STA};
        memcpy(peer.peer_addr, receivers[index], 6);
        error = esp_now_add_peer(&peer);
    }
    for (; sent < 200 && !error; sent++) {
        error = esp_now_send(receivers[sent % 2], (const uint8_t *)"test", 4);
        vTaskDelay(pdMS_TO_TICKS(20));
    }
    esp_now_deinit();
    esp_wifi_stop();
    esp_wifi_deinit();
    esp_event_loop_delete_default();
    printf("radio error=%d sent=%d\n", error, sent);
}

static volatile uint32_t *volatile nowhere;  // the compiler would remove a write to a fixed address 0

void __attribute__((noinline)) crash_here(void)
{
    *nowhere = 1;
}

void __attribute__((noinline)) hang_here(void)
{
    portDISABLE_INTERRUPTS();
    while (true) {
    }
}

static void run_test(const char *name)
{
    if (!strcmp(name, "memory")) show_memory();
    if (!strcmp(name, "tasks")) show_tasks();
    if (!strcmp(name, "wifi")) scan_wifi();
    if (!strcmp(name, "radio")) send_by_radio();
    if (!strcmp(name, "crash")) crash_here();
    if (!strcmp(name, "hang")) hang_here();
    fflush(stdout);
}

static void echo(void *unused)
{
    static uint8_t data[64];
    static char line[65];  // a command can come in pieces, when the computer is busy
    int length = 0;
    while (true) {
        int count = uart_read_bytes(CONSOLE, data, sizeof(data), pdMS_TO_TICKS(20));
        if (count <= 0) continue;
        xSemaphoreTake(output, portMAX_DELAY);
        uart_write_bytes(CONSOLE, data, count);
        uart_wait_tx_done(CONSOLE, portMAX_DELAY);
        for (int index = 0; index < count; index++) {
            if (data[index] == '!') length = 0;  // a command begins, whatever came before
            if (length < (int)sizeof(line) - 1) line[length++] = data[index];
            if (data[index] != '\n') continue;
            line[length - 1] = 0;
            if (length > 7 && !memcmp(line, "!test ", 6)) run_test(line + 6);
            length = 0;
        }
        xSemaphoreGive(output);
    }
}

// The cycle counter stands still while JTAG stops the processor, so the share stays right.
void __attribute__((noinline)) busy(void)
{
    uint32_t begin = esp_cpu_get_cycle_count();
    while (esp_cpu_get_cycle_count() - begin < BUSY_MS * 1000 * CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ) {
    }
}

static void work(void *unused)
{
    TickType_t last = xTaskGetTickCount();
    while (true) {
        busy();
        vTaskDelayUntil(&last, pdMS_TO_TICKS(PERIOD_MS));
    }
}

void app_main(void)
{
    output = xSemaphoreCreateMutex();
    ESP_ERROR_CHECK(uart_driver_install(CONSOLE, 256, 0, 0, NULL, 0));
    printf("reset reason=%d\nboot\n", esp_reset_reason());
    xTaskCreatePinnedToCore(echo, "echo", 6144, NULL, 5, NULL, 0);
    xTaskCreatePinnedToCore(work, "work", 3072, NULL, 4, NULL, 1);
    TickType_t last = xTaskGetTickCount();
    while (true) {
        xSemaphoreTake(output, portMAX_DELAY);
        tick();
        xSemaphoreGive(output);
        vTaskDelayUntil(&last, pdMS_TO_TICKS(1000));
    }
}
