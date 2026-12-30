#!/usr/bin/env bash
# Prints the apps whose smoke test can be affected by a change.
# With no base commit, or one that is gone after a force push, prints every app.
#
# Usage: scripts/changed-apps.sh [base-commit]
set -euo pipefail

base="${1:-}"
cd "$(dirname "$0")/.."

if [ -z "$base" ] || ! git cat-file -e "$base^{commit}" 2>/dev/null; then
  ls -d simaky-*
  exit
fi

git diff --name-only "$base...HEAD" | while read -r file; do
  case "$file" in
    simaky-*/*) echo "${file%%/*}" ;;
    scripts/smoke-test.sh) echo simaky-pterodactyl; echo simaky-pterodactyl-v2-beta ;;
    scripts/smoke-test-*.sh) file=${file#scripts/smoke-test-}; echo "simaky-${file%.sh}" ;;
    scripts/test_echo_*) echo simaky-echo-assistant ;;
  esac
done | sort -u | while read -r app; do
  # An app that the change removed has nothing to test
  if [ -d "$app" ]; then echo "$app"; fi
done
