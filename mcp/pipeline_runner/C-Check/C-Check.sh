# Steps of the pipeline "C-Check", from top to bottom. Its settings are in C-Check.toml.

# CI
step build make
step size --max .text=20000 size -A build/test_ring

# CT
step unit build/test_ring
step memory --with memcheck build/test_ring       # leaks, and access outside the memory
step threads --with helgrind build/test_ring      # two threads that use the same data without a lock
step coverage --min executed=90 make -s coverage  # how many percent of the lines the test has run
