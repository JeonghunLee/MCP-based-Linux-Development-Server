# Steps of the pipeline "Firmware-Size", from top to bottom. Its settings are in Firmware-Size.toml.
# Only CI: it builds and looks at the result. No board, not even a virtual one, has to be free.

step build make
step size --max .text=2000 arm-none-eabi-size -A hello.elf   # fails when the firmware grows too much
step symbols bash -c 'arm-none-eabi-nm hello.elf | grep " T reset"'     # the start of the firmware is there
step sections arm-none-eabi-objdump -h hello.elf                        # for the log
