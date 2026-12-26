# Steps of the pipeline "Board-STM32", from top to bottom. Its settings are in Board-STM32.toml.
# It writes the flash of the board. Replace the texts with those that your firmware prints.

step build make -j8
step size --max .text=500000 arm-none-eabi-size -A build/app.elf

step flash

step boot --expect "boot" --timeout 10
step main --gdb "break main" --gdb "monitor reset halt" --gdb "continue" --gdb "bt" --expect "main"
step after-debug --pause 1 --expect "boot" --timeout 10
