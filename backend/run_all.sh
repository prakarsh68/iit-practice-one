#!/usr/bin/env bash
# Process every N-CMAPSS file inside data_set.zip one at a time (extract -> pipeline -> delete),
# so only one ~3 GB .h5 file is on disk at once.
# Usage: bash backend/run_all.sh /path/to/data_set.zip [DS01 DS03 ...]
set -u -o pipefail
ZIP="$1"; shift
WORK="$(dirname "$ZIP")"
HERE="$(cd "$(dirname "$0")" && pwd)"
IDS=("$@")
if [ ${#IDS[@]} -eq 0 ]; then IDS=(DS01 DS02 DS03 DS04 DS05 DS06 DS07 DS08a DS08c DS08d); fi
for id in "${IDS[@]}"; do
  member=$(unzip -Z1 "$ZIP" | grep -E "N-CMAPSS_${id}(-[0-9]+)?\.h5$" | head -1)
  if [ -z "$member" ]; then echo "[$id] not found in zip"; continue; fi
  file="$WORK/$(basename "$member")"
  [ -f "$file" ] || unzip -q -j "$ZIP" "$member" -d "$WORK"
  if (cd "$HERE" && python3 pipeline.py --h5 "$file" 2>&1 | grep -v "cnn epoch"); then echo "[$id] DONE"; else echo "[$id] FAILED"; fi
  [ "$id" = "DS02" ] || rm -f "$file"
done
echo ALL_FINISHED
