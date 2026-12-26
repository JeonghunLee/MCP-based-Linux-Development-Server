#!/bin/bash
# Install ESP-IDF, and QEMU and OpenOCD for the ESP32, into mcp/tools of the workspace. No sudo, nothing in the system.
# Run it on the server:  bash scripts/setup_esp_idf.sh [workspace]
set -euo pipefail

version=v6.1.1
tools="${1:-$HOME/workspace}/mcp/tools"
[[ -d "$tools" ]] || { echo "$tools does not exist. Install the server first." >&2; exit 1; }
idf="$tools/esp-idf"
export IDF_TOOLS_PATH="$tools/esp-idf-tools"

if [[ ! -d "$idf" ]]; then
    echo "1. ESP-IDF $version"
    rm -rf "$idf.new"  # of an installation that was cut off
    git clone --quiet --depth 1 --branch "$version" --recurse-submodules --shallow-submodules --jobs 8 \
        https://github.com/espressif/esp-idf.git "$idf.new"
    mv "$idf.new" "$idf"
fi
have="$(git -C "$idf" describe --tags --always)"
[[ "$have" == "$version" ]] || { echo "$idf has $have, not $version. Move it away first." >&2; exit 1; }

echo "2. Compiler, OpenOCD, GDB, QEMU, and Python packages"
"$idf/install.sh" esp32 > "$tools/esp-idf-install.log" 2>&1 || { tail -20 "$tools/esp-idf-install.log" >&2; exit 1; }
python3 "$idf/tools/idf_tools.py" install qemu-xtensa cmake ninja >> "$tools/esp-idf-install.log" 2>&1

echo "3. Commands in $tools"
write() {  # name, line that starts the program
    printf '#!/bin/bash\n# Written by scripts/setup_esp_idf.sh\n%s\n' "$2" > "$tools/$1"
    chmod +x "$tools/$1"
}
find_one() {  # the newest version of a program
    local found
    found="$(ls -d "$IDF_TOOLS_PATH"/tools/$1 2>/dev/null | sort -V | tail -1)"
    [[ -n "$found" ]] || { echo "$1 was not installed." >&2; exit 1; }
    echo "$found"
}
write idf.py "export IDF_TOOLS_PATH=\"$IDF_TOOLS_PATH\"; . \"$idf/export.sh\" > /dev/null 2>&1; exec idf.py \"\$@\""
write qemu-system-xtensa "exec \"$(find_one 'qemu-xtensa/*/qemu/bin/qemu-system-xtensa')\" \"\$@\""
write xtensa-esp32-elf-gdb "exec \"$(find_one 'xtensa-esp-elf-gdb/*/xtensa-esp-elf-gdb/bin/xtensa-esp32-elf-gdb')\" \"\$@\""
write openocd-esp32 "exec \"$(find_one 'openocd-esp32/*/openocd-esp32/bin/openocd')\" \"\$@\""
"$tools/idf.py" --version
for program in qemu-system-xtensa xtensa-esp32-elf-gdb openocd-esp32; do
    "$tools/$program" --version 2>&1 | head -1
done
