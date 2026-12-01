#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
for cmd in adb python3 tesseract; do
  command -v "$cmd" >/dev/null || { printf 'Missing required command: %s\n' "$cmd" >&2; exit 1; }
done
python3 -c 'import PIL' >/dev/null 2>&1 || { printf 'Missing Pillow. Install: python3 -m pip install Pillow\n' >&2; exit 1; }

if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--new-game" ) ]]; then
  printf 'Usage: ./sudoku.sh [--new-game]\n' >&2; exit 2
fi
if [[ "${1:-}" == "--new-game" ]]; then
  printf 'Mode: choose new game from completion screen\n'
else
  printf 'Sudoku helper\n1) Main screen\n2) Puzzle already open\n3) Game Completed screen\n'
  read -r -p 'Choose screen [1-3]: ' SCREEN_MODE
fi

mapfile -t DEVICES < <(adb devices | awk 'NR > 1 && $2 == "device" {print $1}')
if [[ ${#DEVICES[@]} -ne 1 ]]; then
  printf 'Need exactly one authorized ADB device; found %d.\n' "${#DEVICES[@]}" >&2
  adb devices -l >&2; exit 1
fi
SERIAL="${DEVICES[0]}"
TMP="${TMPDIR:-/tmp}/sudoku-auto-${SERIAL}"
SCREEN="$TMP.png"

if [[ "${1:-}" == "--new-game" ]]; then SCREEN_MODE=3; fi
case "$SCREEN_MODE" in
  1) MENU_TAP_Y=1945 ;;
  2) MENU_TAP_Y= ;;
  3) MENU_TAP_Y=2071 ;;
  *) printf 'Choose 1, 2, or 3.\n' >&2; exit 2 ;;
esac

GRID_OVERRIDE="${SUDOKU_GRID_OVERRIDE:-}"

if [[ "$SCREEN_MODE" == 2 ]]; then
  if [[ -z "$GRID_OVERRIDE" ]]; then
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  if grep -Eqi 'Pause' <<< "$GAME_TEXT"; then
    printf 'Paused-game overlay found; resuming...\n'
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'Resume')"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.4
    adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
    GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  fi
  if grep -Eq '0/[0-9]+' <<< "$GAME_TEXT"; then
    if grep -Eqi 'Extreme' <<< "$GAME_TEXT"; then
      printf 'Extreme puzzle active; keeping it.\n'
    else
      printf 'Current puzzle is not Extreme. Replace it with new Extreme? [y/N] '
      read -r OVERWRITE
      if [[ "$OVERWRITE" != "y" && "$OVERWRITE" != "Y" ]]; then
        printf 'Keeping current puzzle; no input sent.\n'
        exit 0
      fi
      printf 'Returning to main screen...\n'
      adb -s "$SERIAL" shell input tap 76 170
      sleep 0.5
      adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
      GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
      if ! grep -Eqi 'Sudoku.com|Daily Challenge|All-Time Best Score' <<< "$GAME_TEXT"; then
        printf 'Main screen not verified after back; stopping.\n' >&2; exit 2
      fi
      MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game')"
      read -r X Y <<< "$MENU_POINT"
      adb -s "$SERIAL" shell input tap "$X" "$Y"
      sleep 0.4
      MENU_SCREEN="$TMP-menu.png"
      adb -s "$SERIAL" exec-out screencap -p > "$MENU_SCREEN"
      MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$MENU_SCREEN" 'Extreme')"
      read -r X Y <<< "$MENU_POINT"
      adb -s "$SERIAL" shell input tap "$X" "$Y"
      sleep 0.6
    fi
  elif grep -Eqi 'Sudoku.com|Daily Challenge|All-Time Best Score' <<< "$GAME_TEXT"; then
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game')"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.4
    MENU_SCREEN="$TMP-menu.png"
    adb -s "$SERIAL" exec-out screencap -p > "$MENU_SCREEN"
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$MENU_SCREEN" 'Extreme')"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.6
  else
    printf 'Unrecognized screen; stopping without input.\n' >&2; exit 2
  fi
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  if ! grep -Eqi 'Extreme' <<< "$GAME_TEXT" || ! grep -Eq '0/[0-9]+' <<< "$GAME_TEXT"; then
    printf 'New Extreme puzzle not verified; stopping before OCR/input.\n' >&2; exit 2
  fi
  fi
fi

if [[ "$SCREEN_MODE" == 1 || "$SCREEN_MODE" == 3 ]]; then
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  if [[ "$SCREEN_MODE" == 1 ]] && ! grep -Eqi 'Sudoku.com|Daily Challenge|Continue Game|All-Time Best Score|New Game' <<< "$GAME_TEXT"; then
    printf 'Main screen not detected; cancel.\n' >&2; exit 2
  fi
  if [[ "$SCREEN_MODE" == 3 ]] && ! grep -Eqi 'Game Completed|Best Score|Statistics|New Game' <<< "$GAME_TEXT"; then
    printf 'Game Completed screen not detected; cancel.\n' >&2; exit 2
  fi
  if grep -Eqi 'Pause' <<< "$GAME_TEXT"; then
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'Resume')"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.4
    adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
    GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  fi
  if grep -Eq '0/[0-9]+' <<< "$GAME_TEXT" && ! grep -Eqi 'Game Completed' <<< "$GAME_TEXT"; then
    printf 'Active puzzle detected; refusing to replace it in this mode. Use mode 2.\n' >&2; exit 2
  fi
  if [[ "$SCREEN_MODE" == 1 ]]; then
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game')"
    read -r X Y <<< "$MENU_POINT"
  else
    # Results screen New Game button is fixed in the app layout; OCR often misses this label.
    X=540
    Y=2071
  fi
  adb -s "$SERIAL" shell input tap "$X" "$Y"
  sleep 0.4
  MENU_SCREEN="$TMP-menu.png"
  adb -s "$SERIAL" exec-out screencap -p > "$MENU_SCREEN"
  MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$MENU_SCREEN" 'Extreme')"
  read -r X Y <<< "$MENU_POINT"
  adb -s "$SERIAL" shell input tap "$X" "$Y"
  sleep 0.6
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  if ! grep -Eqi 'Extreme' <<< "$GAME_TEXT" || ! grep -Eq '0/[0-9]+' <<< "$GAME_TEXT"; then
    printf 'New Extreme puzzle not verified; stopping before OCR/input.\n' >&2; exit 2
  fi
fi
read -r -a BOARD_BOUNDS <<< "${SUDOKU_BOARD_BOUNDS:-14 458 1066 1510}"
read -r -a PAD_BOUNDS <<< "${SUDOKU_PAD_BOUNDS:-58 1944 1028 2028}"
if [[ ${#BOARD_BOUNDS[@]} -ne 4 || ${#PAD_BOUNDS[@]} -ne 4 ]]; then
  printf 'Bounds need four integers each.\n' >&2; exit 2
fi
ARGS=(--image "$SCREEN" --ocr-bounds "${BOARD_BOUNDS[@]}" --bounds "${BOARD_BOUNDS[@]}" --pad-bounds "${PAD_BOUNDS[@]}" --serial "$SERIAL")
if [[ -n "$GRID_OVERRIDE" ]]; then
  if [[ ${#GRID_OVERRIDE} -ne 81 || ! "$GRID_OVERRIDE" =~ ^[0-9]{81}$ ]]; then
    printf 'SUDOKU_GRID_OVERRIDE must be exactly 81 digits.\n' >&2; exit 2
  fi
  ARGS=(--grid "$GRID_OVERRIDE" --bounds "${BOARD_BOUNDS[@]}" --pad-bounds "${PAD_BOUNDS[@]}" --serial "$SERIAL")
fi
printf 'OCR + dry-run preview. Check clues and coordinates.\n\n'
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --dry-run
printf '\nPress Enter to fill puzzle, or type anything to cancel.\n'
read -r -p '> ' CONFIRM
if [[ -n "$CONFIRM" ]]; then printf 'Cancelled; no input sent.\n'; exit 0; fi
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --delay "${SUDOKU_DELAY:-0.2}" --confirm
