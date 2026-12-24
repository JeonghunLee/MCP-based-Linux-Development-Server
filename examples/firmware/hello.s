@ Example firmware for the QEMU mps2-an385 board (Cortex-M3).
@ Prints "boot" once after every reset and then "tick" repeatedly on UART0, and echoes its input.
@ Assembled with CRASH defined, it causes a HardFault after the first "tick".

    .syntax unified
    .cpu cortex-m3
    .thumb

    .equ UART0, 0x40004000      @ CMSDK APB UART
    .equ UART_DATA, 0x00
    .equ UART_STATE, 0x04       @ bit 0: transmit buffer full, bit 1: receive buffer full
    .equ UART_CTRL, 0x08        @ bit 0: transmit enable, bit 1: receive enable
    .equ UART_BAUDDIV, 0x10

    .text
    .word 0x20010000            @ initial stack pointer
    .word reset
    .rept 14                    @ remaining system exceptions
    .word fault
    .endr

    .global reset
    .thumb_func
reset:
    ldr r4, =UART0
    movs r0, #16
    str r0, [r4, #UART_BAUDDIV]
    movs r0, #3
    str r0, [r4, #UART_CTRL]
    ldr r0, =boot_message
    bl print
loop:
    ldr r0, =tick_message
    bl print
    .ifdef CRASH
    ldr r7, =0x90000000         @ nothing is mapped here
crash:
    ldr r6, [r7]
    .endif
    bl delay
    b loop

@ Wait, echoing input in the meantime.
    .thumb_func
delay:
    ldr r1, =5000000
delay_loop:
    ldr r2, [r4, #UART_STATE]
    lsls r2, r2, #30            @ bit 1 is now the sign
    bpl no_input
    ldr r3, [r4, #UART_DATA]
    str r3, [r4, #UART_DATA]
no_input:
    subs r1, #1
    bne delay_loop
    bx lr

    .thumb_func
fault:
    b fault

@ Print the zero-terminated string at r0.
    .thumb_func
print:
    ldrb r1, [r0], #1
    cbz r1, print_done
print_wait:
    ldr r2, [r4, #UART_STATE]
    lsls r2, r2, #31
    bne print_wait
    str r1, [r4, #UART_DATA]
    b print
print_done:
    bx lr

    .align 2
    .ltorg
boot_message:
    .asciz "boot\n"
tick_message:
    .asciz "tick\n"
