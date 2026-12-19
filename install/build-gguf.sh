#!/usr/bin/env bash
set -euo pipefail
dest="${1:-$HOME/.local/share/privacy-filter}"
mkdir -p "$dest"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
git clone "${PF_SOURCE:-https://github.com/localai-org/privacy-filter.cpp.git}" "$work/src"
git -C "$work/src" checkout --detach 3b87bf8793f440a20fe8b2dcd00f6f27e3bfd69d
git -C "$work/src" submodule update --init --recursive
cmake -S "$work/src" -B "$work/build" -DCMAKE_BUILD_TYPE=Release \
    -DPF_BUILD_TESTS=OFF -DPF_BUILD_TOOLS=OFF -DGGML_NATIVE=ON \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=OFF
cmake --build "$work/build" -j "${JOBS:-8}" --target pf
g++ -shared -Wl,-z,defs -o "$work/libpf.so" -Wl,--whole-archive \
    "$work/build/libpf.a" -Wl,--no-whole-archive -Wl,--start-group \
    "$work"/build/ggml/src/libggml*.a -Wl,--end-group -fopenmp -pthread -ldl
install -m 755 "$work/libpf.so" "$dest/libpf.so.new"
mv "$dest/libpf.so.new" "$dest/libpf.so"
