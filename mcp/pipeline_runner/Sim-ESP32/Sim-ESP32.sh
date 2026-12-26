# Steps of the pipeline "Sim-ESP32", from top to bottom. Its settings are in Sim-ESP32.toml.

# CI
[ build-sim/sdkconfig -nt sdkconfig.defaults ] || rm -f build-sim/sdkconfig   # it would hide changed defaults
step build idf.py -B build-sim -D SDKCONFIG=build-sim/sdkconfig build

# CD
step flash

# CT
step boot --expect "boot" --timeout 30
step tick --expect "tick 3" --timeout 30
step echo --send "#" --expect "#"
step breakpoint --gdb "break tick" --gdb "continue" --gdb "bt" --expect "tick ("
