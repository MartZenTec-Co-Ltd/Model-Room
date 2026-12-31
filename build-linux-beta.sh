#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  printf '%s\n' 'Build on x86_64 Linux. The produced packages are for x86_64.' >&2
  exit 1
fi
for tool in python3 dpkg-deb mksquashfs; do
  command -v "$tool" >/dev/null || { printf 'Missing build tool: %s\n' "$tool" >&2; exit 1; }
done
python3 -c 'import tkinter' || { printf '%s\n' 'Install python3-tk before building.' >&2; exit 1; }
python3 -m venv .venv-linux-build
.venv-linux-build/bin/python -m pip install --only-binary=:all: -r requirements-build.txt
.venv-linux-build/bin/python tests/check_terminal_agent.py
.venv-linux-build/bin/python tests/check_compute.py
.venv-linux-build/bin/python tests/check_flow.py
.venv-linux-build/bin/python tests/check_auto.py
.venv-linux-build/bin/python tests/check_desktop_input.py
.venv-linux-build/bin/python tests/check_tasks.py
.venv-linux-build/bin/python build_unix.py linux
printf '\n%s\n' 'Local packages are in release/. No files were published.'
