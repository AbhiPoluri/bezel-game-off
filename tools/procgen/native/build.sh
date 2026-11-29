#!/bin/sh
# Builds libmovegraph.dylib (city.py loads it with ctypes; without it city.py runs the Python).
# -ffp-contract=off and no fast-math: the edges must be bit-identical to the Python's.
set -e
cd "$(dirname "$0")"
clang++ -std=c++17 -O3 -ffp-contract=off -fno-fast-math -fno-builtin-pow -Wall -Wextra -shared -fPIC \
    -o libmovegraph.dylib movegraph.cpp search.cpp
echo "built $(pwd)/libmovegraph.dylib"
