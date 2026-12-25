# Steps of the pipeline "server-check". It only looks, and changes nothing.

# Prints a warning for each program that is missing, with what needs it. The report lists the warnings.
look() {
    step "$1" bash -c 'while (($#)); do
        if path=$(command -v "$1"); then echo "$1: $path"; else echo "warning: $1 is not installed: $2"; fi
        shift 2
    done' look "${@:2}"
}

step python linux-dev-pytest --version
step main-mcp linux-dev-main status
look board openocd "flash and debug real boards" qemu-system-arm "virtual board" arm-none-eabi-as "example firmware" gdb-multiarch "step --gdb"
look profilers perf "--with perf" valgrind "--with memcheck, helgrind, massif" strace "--with strace" ltrace "--with ltrace" \
    gdb "--with gdb" vmstat "--with vmstat" tcpdump "--with tcpdump, usbmon"
look reports pandoc "linux-dev-report" github-mcp-server "GitHub issues" git "results on GitHub"
look instruments lsusb "list of USB instruments" gtkwave "window for .vcd files"
