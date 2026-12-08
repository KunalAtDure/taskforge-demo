#!/usr/bin/env bash
# Fails if a factory pull request changes files outside demo-app/ or any protected path.
# Usage: scope-guard.sh <base-sha> <head-sha> <head-ref> <protected-paths-file>
set -euo pipefail
base="$1"; head="$2"; ref="$3"; list="$4"
if [[ "$ref" != factory/* ]]; then
  echo "Not a factory branch ($ref): scope is reviewed by CODEOWNERS."
  exit 0
fi
mapfile -t protected < <(grep -vE '^\s*(#|$)' "$list")
mapfile -t changed < <(git diff --name-only "$base" "$head")
bad=()
for f in "${changed[@]}"; do
  [[ "$f" == demo-app/* ]] || { bad+=("$f (outside demo-app/)"); continue; }
  for p in "${protected[@]}"; do
    if [[ "$p" == */ && "$f" == "$p"* ]] || [[ "$f" == "$p" ]]; then bad+=("$f (protected)"); fi
  done
done
if (( ${#bad[@]} )); then
  echo "::error title=Factory scope violation::This factory pull request changes files it may not change."
  printf '  - %s\n' "${bad[@]}"
  exit 1
fi
echo "Scope guard passed: ${#changed[@]} files, all inside demo-app/ and none protected."
