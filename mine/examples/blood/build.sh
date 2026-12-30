#!/usr/bin/env bash
# Build every job here to WebAssembly (macOS or Linux; on Windows use WSL).
#
# Needs Blood 0.0.27 and a Clang with wasm-ld that targets WebAssembly. wasi-sdk 32 has both:
#   https://github.com/WebAssembly/wasi-sdk/releases/tag/wasi-sdk-32
#
#   WASI_SDK=/path/to/wasi-sdk ./build.sh
set -euo pipefail
cd "$(dirname "$0")"
: "${WASI_SDK:?set WASI_SDK to your wasi-sdk folder}"
export BLOOD_CC="$WASI_SDK/bin/clang" BLOOD_WASM_LD="$WASI_SDK/bin/wasm-ld"
for job in pi hash_search mandelbrot wordcount; do
  blood build "$job.main" --target wasm32-wasip1 -o "$job.wasm"
done
