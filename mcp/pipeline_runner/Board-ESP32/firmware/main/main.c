// Test firmware for an ESP32: prints "boot" and then "tick <number>" every second, and sends back what it receives.
// The function "busy" works for a quarter of the time of the second processor, so that a profiler can be checked with it.
#include <stdint.h>
#include <stdio.h>

#include "driver/uart.h"
#include "esp_cpu.h"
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

static void echo(void *unused)
{
    uint8_t data[64];
    while (true) {
        int count = uart_read_bytes(CONSOLE, data, sizeof(data), pdMS_TO_TICKS(20));
        if (count > 0) {
            xSemaphoreTake(output, portMAX_DELAY);
            uart_write_bytes(CONSOLE, data, count);
            uart_wait_tx_done(CONSOLE, portMAX_DELAY);
            xSemaphoreGive(output);
        }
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
    printf("boot\n");
    xTaskCreatePinnedToCore(echo, "echo", 3072, NULL, 5, NULL, 0);
    xTaskCreatePinnedToCore(work, "work", 3072, NULL, 4, NULL, 1);
    TickType_t last = xTaskGetTickCount();
    while (true) {
        xSemaphoreTake(output, portMAX_DELAY);
        tick();
        xSemaphoreGive(output);
        vTaskDelayUntil(&last, pdMS_TO_TICKS(1000));
    }
}
