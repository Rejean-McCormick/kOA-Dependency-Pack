#!/usr/bin/env bash
# Debian/Ubuntu native or WSL: installs a Linux toolchain, not Windows tools.
set -euo pipefail
packages=(ca-certificates curl git build-essential pkg-config cmake ninja-build
          python3 python3-venv python3-pip unzip zip xz-utils
          sqlite3 graphviz ffmpeg libgl1 libegl1 libxkbcommon-x11-0)
printf 'APT baseline: %s\n' "${packages[*]}"
if [[ "${1:-}" != "--apply" ]]; then
  echo "Plan only. Re-run with --apply to install these packages."
  exit 0
fi
if ! command -v apt-get >/dev/null; then
  echo "Debian or Ubuntu required." >&2; exit 1
fi
if [[ $EUID -eq 0 ]]; then
  apt-get update
  apt-get install -y "${packages[@]}"
else
  sudo apt-get update
  sudo apt-get install -y "${packages[@]}"
fi
echo 'APT baseline installed. Follow docs/WSL.md for uv-managed Python, Node and specialist tooling.'
