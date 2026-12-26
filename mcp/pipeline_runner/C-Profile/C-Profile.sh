# Steps of the pipeline "C-Profile", from top to bottom. Its settings are in C-Profile.toml.

step build make

step time --with time build/test_ring             # how long, and how much memory
step kernel --with strace build/test_ring         # what it asks the kernel for
step functions --with callgrind build/test_ring   # which functions need the most instructions
step heap --with massif build/test_ring           # how its memory grows
