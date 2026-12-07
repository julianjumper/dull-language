#!/usr/bin/env bash
# runs tileND in dull and elevate on the same example
#   scripts/compare_tiling.sh 2,2        tile sizes 2,2 on (Map (Map f))
#   scripts/compare_tiling.sh 2,2 3      tile sizes 2,2 on (Map (Map (Map f)))
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TILE="${1:-2,2}"
DIMS="${2:-$(echo "$TILE" | tr ',' '\n' | wc -l | tr -d ' ')}"
export JAVA_HOME="${JAVA_HOME_17:-/Users/julian/Library/Java/JavaVirtualMachines/openjdk-17.0.2/Contents/Home}"

ELEVATE=$(cd "$ROOT/benches/elevate/shine" && TILE="$TILE" DIMS="$DIMS" \
  sbt -batch -java-home "$JAVA_HOME" "testOnly rise.elevate.dullTry" 2>&1 | grep "^ELEVATE")
INPUT=$(echo "$ELEVATE" | sed -n 's/^ELEVATE input (Dull notation): //p')
E_OUT=$(echo "$ELEVATE" | sed -n 's/^ELEVATE output (Dull notation): //p')
E_IN_E=$(echo "$ELEVATE" | sed -n 's/^ELEVATE input (Elevate notation): //p')
E_OUT_E=$(echo "$ELEVATE" | sed -n 's/^ELEVATE output (Elevate notation): //p')
D_OUT=$("$ROOT/target/release/dull-lang" --input "$INPUT" "$ROOT/benches/cases/dull_programs/tiling.dull" 2>&1 \
  | sed -n 's/^Best expression: //p')

echo "Dull notation"
echo "  input:   $INPUT"
echo "  dull:    $D_OUT"
echo "  elevate: $E_OUT"
echo "Elevate notation"
echo "  input:   $E_IN_E"
echo "  elevate: $E_OUT_E"
if [ "$E_OUT" = "$D_OUT" ]; then echo "SAME"; else echo "DIFFERENT"; exit 1; fi
