#!/usr/bin/env bash
# Stage, verify, and preserve the exact archives documented for Informath 0.4.
set -euo pipefail
if [[ "$(uname -s)" != Linux || "$(uname -m)" != x86_64 ]]; then
  echo "Informath 0.4 documented binaries require Linux x86-64 (including Debian WSL)." >&2; exit 1
fi
dest="${1:-$HOME/.local/share/koa-dependency-pack/informath-0.4-archives}"
base="https://github.com/GrammaticalFramework/informath/releases/download/informath-0.4"
mkdir -p "$dest"
cd "$dest"
fetch() {
  local file="$1" hash="$2" temp
  if [[ -f "$file" ]]; then
    printf '%s  %s\n' "$hash" "$file" | sha256sum --check
    return
  fi
  temp="$(mktemp)"
  if ! curl --fail --show-error --silent --location --proto '=https' --proto-redir '=https' "$base/$file" -o "$temp"; then
    rm -f "$temp"; return 1
  fi
  if ! printf '%s  %s\n' "$hash" "$temp" | sha256sum --check; then
    rm -f "$temp"; return 1
  fi
  mv -n "$temp" "$file"
  rm -f "$temp"
  printf '%s  %s\n' "$hash" "$file" | sha256sum --check
}
fetch RunInformath-0.4-linux-x86.tgz 207f9d0e845b4364fa018cd70ada9eeb3be1d78163c04646bd92b4f69c6b5615
fetch Informath-grammars-0.4.tgz d5228fda1e96618296d56462d892c50a9eb95ac270bdaaf4edb47a091ce025ca
echo "Verified official archives saved to: $dest"
echo "Extraction, environment wiring and qualification remain explicit steps (docs/SPECIALIZED.md)."
