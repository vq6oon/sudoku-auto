#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

command -v adb >/dev/null || { printf 'Missing adb (Android Platform Tools).\n' >&2; exit 1; }
command -v python3 >/dev/null || { printf 'Missing python3.\n' >&2; exit 1; }
command -v tesseract >/dev/null || { printf 'Missing tesseract. Install Tesseract OCR first.\n' >&2; exit 1; }
python3 -c 'import PIL' >/dev/null 2>&1 || { printf 'Missing Pillow. Install with: python3 -m pip install Pillow\n' >&2; exit 1; }

mapfile -t DEVICES < <(adb devices | awk 'NR > 1 && $2 == "device" {print $1}')
if [[ ${#DEVICES[@]} -ne 1 ]]; then
  printf 'Expected exactly one authorized ADB device; found %d.\n' "${#DEVICES[@]}" >&2
  adb devices -l >&2
  exit 1
fi
SERIAL="${DEVICES[0]}"
SCREEN="${TMPDIR:-/tmp}/sudoku-auto-${SERIAL}.png"
adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
printf 'Screenshot saved: %s\n' "$SCREEN"
printf 'Enter Sudoku board bounds in screenshot pixels: left top right bottom\n'
read -r -p '> ' LEFT TOP RIGHT BOTTOM
if [[ ! "$LEFT $TOP $RIGHT $BOTTOM" =~ ^[0-9]+\ [0-9]+\ [0-9]+\ [0-9]+$ ]]; then
  printf 'Bounds must be four non-negative integers.\n' >&2
  exit 2
fi

ARGS=(--image "$SCREEN" --ocr-bounds "$LEFT" "$TOP" "$RIGHT" "$BOTTOM" --bounds "$LEFT" "$TOP" "$RIGHT" "$BOTTOM" --serial "$SERIAL")
printf '\nDry run: review OCR grid, solution, and tap coordinates.\n\n'
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --dry-run
printf '\nIf OCR grid and tap coordinates are correct, type ENTER to fill phone. Ctrl-C cancels.\n'
read -r -p '> ' CONFIRM
if [[ -n "$CONFIRM" ]]; then
  printf 'Cancelled; no phone input sent.\n'
  exit 0
fi
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --confirm
