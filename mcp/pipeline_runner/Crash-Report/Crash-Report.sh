# Steps of the pipeline "Crash-Report", from top to bottom. Its settings are in Crash-Report.toml.
# The firmware crashes on purpose. The pipeline passes when the place of the crash is found.

step build make
step flash
step alive --expect "tick"                                     # it runs until here
step where --pause 1 --gdb "bt" --expect "fault"               # the processor is in the handler of the fault
step address --gdb "print/x \$r7" --expect "0x90000000"        # the address that does not exist
