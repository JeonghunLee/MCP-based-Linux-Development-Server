// Test firmware for an ESP32: prints "boot" and then "tick <number>" every second, and sends back what it receives.
#include <stdint.h>
#include <stdio.h>

#include "driver/uart.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define CONSOLE UART_NUM_0

volatile uint32_t tick_count;    // read through JTAG
volatile uint32_t jtag_test[4];  // written and read back through JTAG; the firmware never uses it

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
            uart_write_bytes(CONSOLE, data, count);
        }
    }
}

void app_main(void)
{
    ESP_ERROR_CHECK(uart_driver_install(CONSOLE, 256, 0, 0, NULL, 0));
    printf("boot\n");
    xTaskCreate(echo, "echo", 3072, NULL, 5, NULL);
    while (true) {
        tick();
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
