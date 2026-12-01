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

if [[ "$SCREEN_MODE" == 2 ]]; then
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  if grep -Eqi 'Pause' <<< "$GAME_TEXT"; then
    printf 'Paused-game overlay found; tap Resume Game.\n'
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'Resume')"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.4
    adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
    GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  fi
  if grep -Eq '0/[0-9]+' <<< "$GAME_TEXT"; then
    if grep -Eqi 'Extreme' <<< "$GAME_TEXT"; then
      printf 'Active Extreme puzzle detected; keeping current game.\n'
    else
      printf 'Active non-Extreme puzzle detected. Replace it with a new Extreme game? [y/N] '
      read -r OVERWRITE
      if [[ "$OVERWRITE" != "y" && "$OVERWRITE" != "Y" ]]; then
        printf 'Keeping current puzzle; no input sent.\n'
        exit 0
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
      adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
      GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
    fi
  elif grep -Eqi 'New Game|Continue Game|Daily Challenge|All-Time Best Score' <<< "$GAME_TEXT"; then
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
    adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
    GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  else
    printf 'Unrecognized screen; stopping without input.\n' >&2; exit 2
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
    printf 'Paused-game overlay found; tap Resume Game.\n'
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'Resume')"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.4
    adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
    GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  fi
  if grep -Eqi 'Extreme' <<< "$GAME_TEXT" && grep -q '0/3' <<< "$GAME_TEXT"; then
    printf 'Puzzle already active; not opening New Game.\n'
  else
    printf 'Opening New Game difficulty menu...\n'
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game')"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.4
    MENU_SCREEN="$TMP-menu.png"
    adb -s "$SERIAL" exec-out screencap -p > "$MENU_SCREEN"
    MENU_POINT="$(python3 "$ROOT/sudoku.py" --find-text "$MENU_SCREEN" 'Extreme')"
    read -r X Y <<< "$MENU_POINT"
    printf 'Selecting Extreme at (%s,%s)...\n' "$X" "$Y"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.6
  fi
fi

adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
if ! grep -Eqi 'Extreme' <<< "$GAME_TEXT" || ! grep -q '0/3' <<< "$GAME_TEXT"; then
  printf 'Active Extreme puzzle not verified; stopping before solving.\n' >&2; exit 2
fi

read -r -a BOARD_BOUNDS <<< "${SUDOKU_BOARD_BOUNDS:-14 458 1066 1510}"
read -r -a PAD_BOUNDS <<< "${SUDOKU_PAD_BOUNDS:-58 1944 1028 2028}"
if [[ ${#BOARD_BOUNDS[@]} -ne 4 || ${#PAD_BOUNDS[@]} -ne 4 ]]; then
  printf 'Bounds need four integers each.\n' >&2; exit 2
fi
ARGS=(--image "$SCREEN" --ocr-bounds "${BOARD_BOUNDS[@]}" --bounds "${BOARD_BOUNDS[@]}" --pad-bounds "${PAD_BOUNDS[@]}" --serial "$SERIAL")
printf 'OCR + dry-run preview. Check clues and coordinates.\n\n'
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --dry-run
printf '\nPress Enter to fill puzzle, or type anything to cancel.\n'
read -r -p '> ' CONFIRM
if [[ -n "$CONFIRM" ]]; then printf 'Cancelled; no input sent.\n'; exit 0; fi
python3 "$ROOT/sudoku.py" "${ARGS[@]}" --delay "${SUDOKU_DELAY:-0.2}" --confirm
