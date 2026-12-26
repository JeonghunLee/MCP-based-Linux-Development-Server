# Steps of the pipeline "Board-ESP32", from top to bottom. Its settings are in Board-ESP32.toml.
# It writes the flash of the board: the firmware that was there is gone afterwards.

# CI
step build idf.py -B build-board -D SDKCONFIG=build-board/sdkconfig build

# CD
step flash

# CT
step boot --expect "boot" --timeout 30
step tick --expect "tick 3" --timeout 30
step echo --send "#" --expect "#"
step breakpoint --gdb "hbreak tick" --gdb "continue" --gdb "bt" --expect "tick ("
step after-debug --expect "tick" --timeout 10
