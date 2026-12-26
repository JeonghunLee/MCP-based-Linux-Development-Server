# Steps of the pipeline "server-check". It only looks, and changes nothing.

# Prints a warning for each program that is missing, with what needs it. The report lists the warnings.
look() {
    step "$1" bash -c 'while (($#)); do
        if path=$(command -v "$1"); then echo "$1: $path"; else echo "warning: $1 is not installed: $2"; fi
        shift 2
    done' look "${@:2}"
}

step python lnxdev-pytest --version
step main-mcp lnxdev-main_mcp status
look board openocd "flash and debug real boards" qemu-system-arm "virtual board" arm-none-eabi-as "example firmware" gdb-multiarch "step --gdb"
look profilers perf "--with perf" valgrind "--with memcheck, helgrind, massif, callgrind" strace "--with strace" ltrace "--with ltrace" \
    gdb "--with gdb" vmstat "--with vmstat" tcpdump "--with tcpdump, usbmon" iperf3 "speed of the network" gprof "--with gprof" uftrace "--with uftrace"
look reports pandoc "lnxdev-report" github-mcp-server "GitHub issues" git "results on GitHub"
look instruments lsusb "list of USB instruments" gtkwave "window for .vcd files"
