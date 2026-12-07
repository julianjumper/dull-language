#!/usr/bin/env bash
# hardware and software versions of the evaluation machine, written to results/ENV.md
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/results/ENV.md"
JAVA_HOME="${JAVA_HOME_17:-/Users/julian/Library/Java/JavaVirtualMachines/openjdk-17.0.2/Contents/Home}"
EGG_RISE="$ROOT/../egg-rise"
{
  echo "# Evaluation environment"
  echo
  echo "| | |"
  echo "|---|---|"
  echo "| date | $(date '+%Y-%m-%d %H:%M') |"
  echo "| machine | $(sysctl -n hw.model) |"
  echo "| cpu | $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.physicalcpu) cores |"
  echo "| memory | $(( $(sysctl -n hw.memsize) / 1024 / 1024 / 1024 )) GB |"
  echo "| os | $(sw_vers -productName) $(sw_vers -productVersion) ($(sw_vers -buildVersion)) |"
  echo "| rustc | $(rustc --version) |"
  echo "| egg (dull) | $(grep -A1 '^name = "egg"' "$ROOT/Cargo.lock" | sed -n 's/version = "\(.*\)"/\1/p') |"
  echo "| egg (egg-rise) | $(grep -A1 '^name = "egg"' "$EGG_RISE/Cargo.lock" 2>/dev/null | sed -n 's/version = "\(.*\)"/\1/p') |"
  echo "| dull commit | $(git -C "$ROOT" rev-parse --short HEAD)$([ -n "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ] && echo " (dirty)") |"
  echo "| egg-rise commit | $(git -C "$EGG_RISE" rev-parse --short HEAD 2>/dev/null) |"
  echo "| java | $("$JAVA_HOME/bin/java" -version 2>&1 | head -1) |"
  echo "| shine (elevate) commit | $(git -C "$ROOT/benches/elevate/shine" rev-parse --short HEAD 2>/dev/null) |"
  echo "| python | $("$ROOT/.venv/bin/python" --version 2>&1) |"
} > "$OUT"
cat "$OUT"
