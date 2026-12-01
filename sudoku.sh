#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

command -v adb >/dev/null || { printf 'Missing adb (Android Platform Tools).\n' >&2; exit 1; }
command -v python3 >/dev/null || { printf 'Missing python3.\n' >&2; exit 1; }
command -v tesseract >/dev/null || { printf 'Missing tesseract. Install Tesseract OCR first.\n' >&2; exit 1; }
python3 -c 'import PIL' >/dev/null 2>&1 || { printf 'Missing Pillow. Install with: python3 -m pip install Pillow\n' >&2; exit 1; }

if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--new-game" ) ]]; then
  printf 'Usage: ./sudoku.sh [--new-game]\n' >&2
  exit 2
fi
NEW_GAME=false
if [[ "${1:-}" == "--new-game" ]]; then NEW_GAME=true; fi

mapfile -t DEVICES < <(adb devices | awk 'NR > 1 && $2 == "device" {print $1}')
if [[ ${#DEVICES[@]} -ne 1 ]]; then
  printf 'Expected exactly one authorized ADB device; found %d.\n' "${#DEVICES[@]}" >&2
  adb devices -l >&2
  exit 1
fi
SERIAL="${DEVICES[0]}"
SCREEN="${TMPDIR:-/tmp}/sudoku-auto-${SERIAL}.png"

if [[ "$NEW_GAME" == true ]]; then
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  if ! grep -Eqi 'Game Completed' <<< "$GAME_TEXT"; then
    printf 'Not on Game Completed screen; --new-game refuses to interrupt active game.\n' >&2
    exit 2
  fi
  printf 'Opening New Game menu...\n'
  adb -s "$SERIAL" shell input tap 540 2071
  sleep 0.5
  MENU_SCREEN="${TMPDIR:-/tmp}/sudoku-auto-menu-${SERIAL}.png"
  adb -s "$SERIAL" exec-out screencap -p > "$MENU_SCREEN"
  MENU_TEXT="$(tesseract "$MENU_SCREEN" stdout --psm 11 2>/dev/null || true)"
  if ! grep -Eqi 'Extreme' <<< "$MENU_TEXT"; then
    printf 'Extreme difficulty menu not detected; stopping before selection.\n' >&2
    exit 2
  fi
  printf 'Selecting Extreme...\n'
  adb -s "$SERIAL" shell input tap 540 2070
  sleep 0.7
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  NEW_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  if ! grep -Eqi 'Extreme' <<< "$NEW_TEXT" || ! grep -q '0/3' <<< "$NEW_TEXT"; then
    printf 'Extreme puzzle not verified; stopping before solve/input.\n' >&2
    exit 2
  fi
fi

adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
printf 'Screenshot saved: %s\n' "$SCREEN"

# Defaults calibrated on this user's 1080x2400 layout. Override for other layouts.
read -r -a BOARD_BOUNDS <<< "${SUDOKU_BOARD_BOUNDS:-14 458 1066 1510}"
read -r -a PAD_BOUNDS <<< "${SUDOKU_PAD_BOUNDS:-58 1944 1028 2028}"
if [[ ${#BOARD_BOUNDS[@]} -ne 4 || ${#PAD_BOUNDS[@]} -ne 4 ]]; then
  printf 'Bounds must each contain four integers. Set SUDOKU_BOARD_BOUNDS and SUDOKU_PAD_BOUNDS.\n' >&2
  exit 2
fi

ARGS=(--image "$SCREEN" --ocr-bounds "${BOARD_BOUNDS[@]}" --bounds "${BOARD_BOUNDS[@]}" --pad-bounds "${PAD_BOUNDS[@]}" --serial "$SERIAL")
printf 'Using board bounds: %s; keypad bounds: %s\n' "${BOARD_BOUNDS[*]}" "${PAD_BOUNDS[*]}"
printf '\nDry run: review OCR grid, solution, and tap coordinates.\n\n'
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --dry-run
printf '\nIf grid and taps look correct, press Enter to fill phone. Type anything to cancel.\n'
read -r -p '> ' CONFIRM
if [[ -n "$CONFIRM" ]]; then
  printf 'Cancelled; no phone input sent.\n'
  exit 0
fi
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --delay "${SUDOKU_DELAY:-0.2}" --confirm
