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
for program in idf.py qemu-system-xtensa xtensa-esp32-elf-gdb esptool.py; do
    cat > "$tools/$program" <<END
#!/bin/bash
# Written by scripts/setup_esp_idf.sh: $program with the environment of ESP-IDF
export IDF_TOOLS_PATH="$IDF_TOOLS_PATH"
. "$idf/export.sh" > /dev/null 2>&1
exec $program "\$@"
END
    chmod +x "$tools/$program"
done
"$tools/idf.py" --version
"$tools/qemu-system-xtensa" --version | head -1
