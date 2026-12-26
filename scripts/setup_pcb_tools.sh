#!/bin/bash
# Install the PCB tools that Ubuntu does not have, into mcp/tools of the workspace. No sudo, nothing in the system.
# Run it on the server:  bash scripts/setup_pcb_tools.sh [copper] [libraries] [boards] [gnuradio] [openems] [xyce]
#   copper     FastHenry and FastCap: resistance, inductance, and capacitance of tracks, and the
#              calculation of their impedance (1 minute; needs gcc, g++, cmake, python3-venv)
#   libraries  Symbols and footprints of KiCad, to draw your own circuits
#   boards     The reference board of TI for the AM62A7, from ti.com, to check the tools (180 MB; needs KiCad)
#   gnuradio   GNU Radio: signals and spectra (2.3 GB)
#   openems    openEMS: fields of fast signals (2.6 GB, is built here)
#   xyce       Xyce: very large circuits (is built here, takes long)
# Without a name it installs copper and libraries. WORKSPACE is ~/workspace, if it is not set.
set -euo pipefail

tools="${WORKSPACE:-$HOME/workspace}/mcp/tools"
source="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="${XDG_CACHE_HOME:-$HOME/.cache}/pcb-build"
jobs="${JOBS:-4}"
[[ -d "$tools" ]] || { echo "$tools does not exist. Install the server first." >&2; exit 1; }
mkdir -p "$work"
cd "$work"
renice -n 19 $$ > /dev/null  # tests on the same server are more important

fetch() {  # folder, address, commit or tag
    [[ -d "$1/.git" ]] && return
    rm -rf "$1.new"  # of an installation that was cut off
    git init --quiet "$1.new"
    git -C "$1.new" fetch --quiet --depth 1 "$2" "$3"
    git -C "$1.new" checkout --quiet FETCH_HEAD
    git -C "$1.new" submodule --quiet update --init --recursive --depth 1
    mv "$1.new" "$1"
}
logged() {  # log, command: show the end of the log only if the command fails
    local log="$work/$1.log"
    shift
    "$@" >> "$log" 2>&1 || { tail -30 "$log" >&2; echo "Failed, see $log" >&2; exit 1; }
}
write() {  # name, line that starts the program
    printf '#!/bin/bash\n# Written by scripts/setup_pcb_tools.sh\n%s\n' "$2" > "$tools/$1"
    chmod +x "$tools/$1"
}
conda() {  # programs and libraries of conda-forge, without an installation in the system
    if [[ ! -x mm/bin/micromamba ]]; then
        python3 - <<'PYTHON'
import hashlib, json, os, tarfile, urllib.request
SITE = "https://conda.anaconda.org/conda-forge/linux-64/"
files = json.load(urllib.request.urlopen("https://api.anaconda.org/package/conda-forge/micromamba/files", timeout=60))
files = [file for file in files if file["basename"].startswith("linux-64/") and file["basename"].endswith(".tar.bz2")]
newest = max(files, key=lambda file: file["upload_time"])
data = urllib.request.urlopen(SITE + newest["basename"].split("/")[1], timeout=300).read()
if hashlib.sha256(data).hexdigest() != newest["sha256"]:
    raise SystemExit("micromamba was changed on its way")
with open("mm.tar.bz2", "wb") as file:
    file.write(data)
with tarfile.open("mm.tar.bz2") as archive:
    archive.extract("bin/micromamba", "mm", filter="data")
PYTHON
    fi
    MAMBA_ROOT_PREFIX="$work/mamba" ./mm/bin/micromamba "$@"
}
libraries_for_builds() {  # openEMS and Xyce are built with the same compiler and libraries
    [[ -e "$tools/pcb/.complete" ]] || logged conda conda create -y -q -p "$tools/pcb" -c conda-forge --override-channels \
        python=3.12 numpy cython h5py matplotlib-base setuptools pip cxx-compiler c-compiler fortran-compiler cmake make ninja \
        flex bison git boost-cpp cgal-cpp eigen=3.4 vtk-base vtk-io-ffmpeg liblzma-devel tbb-devel hdf5 tinyxml fftw suitesparse libblas liblapack
    touch "$tools/pcb/.complete"
    set +u  # the scripts of the compiler read variables that do not exist
    eval "$(MAMBA_ROOT_PREFIX="$work/mamba" ./mm/bin/micromamba shell activate -s bash -p "$tools/pcb")"
    set -u
    export CMAKE_PREFIX_PATH="$tools/pcb"
}

copper() {
    fetch fasthenry https://github.com/ediloren/FastHenry2 363e43ed57ad3b9affa11cba5a86624fad0edaa9
    (cd fasthenry && logged fasthenry sh ./config x64 && logged fasthenry make CFLAGS="-O2 -m64 -DFOUR -fcommon -std=gnu89 -w" fasthenry)
    cp fasthenry/bin/fasthenry "$tools/"
    fetch fastcap https://github.com/klayoutmatthias/FastCap2 caffa2f8f91696990af2a8bd8fadd675c23df58d
    python3 - <<'PYTHON'
import re
from pathlib import Path
file = Path("fastcap/CMakeLists.txt")  # without its unit tests and its Python module, which need more libraries
parts = re.split(r"(?m)^# -{20,}\n(?=# )", file.read_text())
text = "\n".join(part for part in parts if not part.startswith(("# unit tests", "# Python module")))
file.write_text(text.replace("enable_testing()", "").replace("find_package(GTest REQUIRED)", ""))
PYTHON
    logged fastcap cmake -S fastcap -B fastcap/build -DCMAKE_BUILD_TYPE=Release
    logged fastcap cmake --build fastcap/build -j "$jobs"
    cp fastcap/build/fastcap fastcap/build/cubegen "$tools/"
    [[ -x "$tools/pcb-calculation/bin/python" ]] || logged copper python3 -m venv "$tools/pcb-calculation"
    logged copper "$tools/pcb-calculation/bin/python" -m pip install --quiet 'numpy>=2,<3' 'scipy>=1.14,<2'
    write pcb-python "exec \"$tools/pcb-calculation/bin/python\" \"\$@\""
}

libraries() {
    mkdir -p deb
    (cd deb && rm -f kicad-*.deb && logged libraries apt-get download kicad-symbols kicad-footprints)
    for file in deb/kicad-*.deb; do dpkg -x "$file" "$tools/kicad-libraries"; done
    local from="$tools/kicad-libraries/usr/share/kicad" version settings kind
    version="$(kicad-cli version | cut -d. -f1).0"
    settings="${XDG_CONFIG_HOME:-$HOME/.config}/kicad/$version"
    mkdir -p "$settings"
    for kind in sym fp; do
        [[ -e "$settings/$kind-lib-table" ]] && { echo "   $settings/$kind-lib-table is yours and stays as it is"; continue; }
        sed -E "s#\\$\{KICAD[0-9]+_SYMBOL_DIR\}#$from/symbols#; s#\\$\{KICAD[0-9]+_FOOTPRINT_DIR\}#$from/footprints#" \
            "$from/template/$kind-lib-table" > "$settings/$kind-lib-table"
    done
}

boards() {
    logged boards python3 "$source/mcp/pytest/test_tools/boards.py" "$tools/boards"
}

gnuradio() {
    [[ -x "$tools/gnuradio/bin/python" ]] || logged gnuradio conda create -y -q -p "$tools/gnuradio" -c conda-forge --override-channels gnuradio
    write gnuradio-python "exec \"$tools/gnuradio/bin/python\" \"\$@\""
}

openems() {
    libraries_for_builds
    fetch openems https://github.com/thliebig/openEMS-Project 974294ba7d812ef5a46a4760593057aee7ce6866  # v0.37.0
    export CXXFLAGS="$CXXFLAGS -Wno-template-body"  # new compilers also check the parts of CGAL that are never used
    (cd openems && logged openems ./update_openEMS.sh "$tools/pcb" --disable-GUI --python --njobs="$jobs" --skip-dep-check)
    write openems-python "exec \"$tools/pcb/venv/bin/python\" \"\$@\""
}

xyce() {
    libraries_for_builds
    fetch xyce https://github.com/Xyce/Xyce a592a42ae7472151d1c8e3bca0ca62d27476f2f3  # 7.10.0
    fetch trilinos https://github.com/trilinos/Trilinos refs/heads/trilinos-release-14-4-branch
    # Two functions that nobody calls, with a wrong name inside: new compilers stop there.
    sed -i '/sort_option(/d' trilinos/packages/kokkos-kernels/sparse/src/KokkosSparse_spadd_handle.hpp
    logged xyce cmake -G Ninja -C xyce/cmake/trilinos/trilinos-base.cmake -S trilinos -B tri-build -D CMAKE_INSTALL_PREFIX="$work/tri-inst" \
        -D CMAKE_BUILD_TYPE=Release -D AMD_LIBRARY_DIRS="$tools/pcb/lib" -D AMD_INCLUDE_DIRS="$tools/pcb/include/suitesparse" -D CMAKE_POLICY_VERSION_MINIMUM=3.5
    logged xyce cmake --build tri-build -j "$jobs" -t install
    logged xyce cmake -G Ninja -S xyce -B xy-build -D CMAKE_INSTALL_PREFIX="$tools/xyce" -D CMAKE_BUILD_TYPE=Release \
        -D Trilinos_ROOT="$work/tri-inst" -D CMAKE_INSTALL_RPATH="$tools/pcb/lib"
    logged xyce cmake --build xy-build -j "$jobs" -t install
    write Xyce "exec \"$tools/xyce/bin/Xyce\" \"\$@\""
}

[[ $# -gt 0 ]] || set -- copper libraries
for name in "$@"; do
    case "$name" in
        copper | libraries | boards | gnuradio | openems | xyce) ;;
        *) echo "Unknown: $name. Known: copper, libraries, boards, gnuradio, openems, xyce" >&2; exit 2 ;;
    esac
done
for name in "$@"; do
    echo "$name ..."
    : > "$work/$name.log"
    "$name"
    echo "$name is installed in $tools"
done
