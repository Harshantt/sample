#!/usr/bin/env bash
set -euo pipefail

python3 mini_c_compiler.py tests/smoke.c -o tests/smoke
./tests/smoke

python3 mini_c_compiler.py examples/fib.c -o tests/fib
set +e
./tests/fib
rc=$?
set -e
if [[ "$rc" -ne 33 ]]; then
  echo "fib expected exit code 33, got $rc"
  exit 1
fi

echo "All tests passed"
