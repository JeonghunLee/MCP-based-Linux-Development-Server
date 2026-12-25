# Steps of the pipeline "hello", from top to bottom. Its settings are in hello.toml.

# CI
step build make

# CD
step flash

# CT
step file linux-dev-pytest -q -p no:cacheprovider "$MCP_DIR/pytest/hello"
step boot --expect "tick"
step echo --send "#" --expect "#"
step print --gdb "break print" --gdb "continue" --gdb "bt" --expect "print"
step hot-spots --profile 3
