#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
for cmd in adb tesseract; do
  command -v "$cmd" >/dev/null || { printf 'Missing required command: %s\n' "$cmd" >&2; exit 1; }
done
# Use the venv python from hermes environment
PYTHON="${SUDOKU_PYTHON:-/home/vq6oon/.hermes/installs/b7009bb824430dbf/environments/d9c5a37f0782481b89e982b9f3de8d70/venv/bin/python}"
"$PYTHON" -c 'import PIL' >/dev/null 2>&1 || { printf 'Missing Pillow. Install: python3 -m pip install Pillow\n' >&2; exit 1; }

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

# After a difficulty is picked the app shows a "Only N% of players were able to
# solve this puzzle!" overlay for a moment; the first tap is swallowed by it.
dismiss_startup_overlay() {
  local tries=0
  while (( tries < 8 )); do
    adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
    GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
    if ! grep -Eqi 'players were able to solve|players solved this|were able to solve this' <<< "$GAME_TEXT"; then
      return 0
    fi
    # Tap the header (score/timer row), never a board cell.
    adb -s "$SERIAL" shell input tap 540 300
    sleep 0.6
    tries=$((tries + 1))
  done
  printf 'Startup overlay did not clear; continuing after a final wait.\n' >&2
  sleep 1
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
  return 0
}

# The completion screen fades in after the last digit, so a single capture can
# land on the still-solved board. Poll briefly for the results text.
wait_for_completed_screen() {
  local tries=0
  while (( tries < 10 )); do
    adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
    GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
    if grep -Eqi 'Share Your Feedback' <<< "$GAME_TEXT"; then
      adb -s "$SERIAL" shell input tap 930 794
      sleep 0.5
      continue
    fi
    if grep -Eqi 'Almost There|Keep Going' <<< "$GAME_TEXT"; then
      adb -s "$SERIAL" shell input tap 540 2090
      sleep 0.5
      continue
    fi
    if grep -Eqi 'Game Completed|Best Score|Statistics|New Game' <<< "$GAME_TEXT"; then
      return 0
    fi
    sleep 0.7
    tries=$((tries + 1))
  done
  return 1
}

if [[ "${1:-}" == "--new-game" ]]; then SCREEN_MODE=3; fi
case "$SCREEN_MODE" in
  1|3)
    printf 'Difficulty: 1) Easy  2) Medium  3) Hard  4) Expert  5) Master  6) Extreme\n'
    read -r -p 'Choose difficulty [1-6]: ' DIFFICULTY_CHOICE
    case "$DIFFICULTY_CHOICE" in
      1) DIFFICULTY=Easy ;;
      2) DIFFICULTY=Medium ;;
      3) DIFFICULTY=Hard ;;
      4) DIFFICULTY=Expert ;;
      5) DIFFICULTY=Master ;;
      6) DIFFICULTY=Extreme ;;
      *) printf 'Choose a difficulty from 1 to 6.\n' >&2; exit 2 ;;
    esac
    ;;
  2) DIFFICULTY= ;;
  *) printf 'Choose 1, 2, or 3.\n' >&2; exit 2 ;;
esac
read -r -p 'How many puzzles to solve? [1-99]: ' RUN_COUNT
if [[ ! "$RUN_COUNT" =~ ^([1-9]|[1-9][0-9])$ ]]; then
  printf 'Puzzle count must be an integer from 1 to 99.\n' >&2; exit 2
fi
if [[ "$SCREEN_MODE" == 2 && "$RUN_COUNT" -gt 1 ]]; then
  printf 'Difficulty for additional puzzles: 1) Easy  2) Medium  3) Hard  4) Expert  5) Master  6) Extreme\n'
  read -r -p 'Choose difficulty [1-6]: ' DIFFICULTY_CHOICE
  case "$DIFFICULTY_CHOICE" in
    1) DIFFICULTY=Easy ;;
    2) DIFFICULTY=Medium ;;
    3) DIFFICULTY=Hard ;;
    4) DIFFICULTY=Expert ;;
    5) DIFFICULTY=Master ;;
    6) DIFFICULTY=Extreme ;;
    *) printf 'Choose a difficulty from 1 to 6.\n' >&2; exit 2 ;;
  esac
fi
if [[ "$RUN_COUNT" -gt 1 && -n "${SUDOKU_GRID_OVERRIDE:-}" ]]; then
  printf 'Puzzle loops cannot be combined with SUDOKU_GRID_OVERRIDE.\n' >&2; exit 2
fi

GRID_OVERRIDE="${SUDOKU_GRID_OVERRIDE:-}"

for ((PUZZLE_INDEX=1; PUZZLE_INDEX<=RUN_COUNT; PUZZLE_INDEX++)); do
  printf 'Puzzle %d/%d\n' "$PUZZLE_INDEX" "$RUN_COUNT"
  if [[ "$PUZZLE_INDEX" -gt 1 ]]; then
    SCREEN_MODE=3
    if ! wait_for_completed_screen; then
      printf 'Completed puzzle screen not detected; stopping before next puzzle.\n' >&2; exit 2
    fi
  fi

  if [[ "$SCREEN_MODE" == 2 && "$PUZZLE_INDEX" -eq 1 ]]; then
    if [[ -z "$GRID_OVERRIDE" ]]; then
      adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
      GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
      if grep -Eqi 'Pause' <<< "$GAME_TEXT"; then
        printf 'Paused-game overlay found; resuming...\n'
        MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$SCREEN" 'Resume')"
        read -r X Y <<< "$MENU_POINT"
        adb -s "$SERIAL" shell input tap "$X" "$Y"
        sleep 0.4
        adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
        GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
      fi
      if grep -Eq '0/[0-9]+' <<< "$GAME_TEXT"; then
        printf 'Active puzzle detected; solving it.\n'
      elif grep -Eqi 'Sudoku.com|Daily Challenge|All-Time Best Score' <<< "$GAME_TEXT"; then
        if [[ "$PUZZLE_INDEX" -eq 1 ]]; then
          printf 'Main screen detected; starting the first puzzle.\n'
        fi
        MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game')"
        read -r X Y <<< "$MENU_POINT"
        adb -s "$SERIAL" shell input tap "$X" "$Y"
        sleep 0.4
        MENU_SCREEN="$TMP-menu.png"
        adb -s "$SERIAL" exec-out screencap -p > "$MENU_SCREEN"
        MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$MENU_SCREEN" "$DIFFICULTY")"
        read -r X Y <<< "$MENU_POINT"
        adb -s "$SERIAL" shell input tap "$X" "$Y"
        sleep 0.6
      else
        printf 'Unrecognized screen; stopping without input.\n' >&2; exit 2
      fi
      adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
      GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
      if ! grep -Eq '0/[0-9]+' <<< "$GAME_TEXT"; then
        printf 'No active puzzle found; stopping before OCR/input.\n' >&2; exit 2
      fi
    fi
  fi

  if [[ "$SCREEN_MODE" == 1 || "$SCREEN_MODE" == 3 ]]; then
    if [[ "$PUZZLE_INDEX" -gt 1 ]]; then
      SCREEN_MODE=3
    fi
    if [[ "$SCREEN_MODE" == 3 ]]; then
      if ! wait_for_completed_screen; then
        printf 'Game Completed screen not detected; cancel.\n' >&2; exit 2
      fi
    else
      screen_seen=0
      for _ in 1 2 3 4 5 6; do
        adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
        GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
        if grep -Eqi 'Share Your Feedback' <<< "$GAME_TEXT"; then
          adb -s "$SERIAL" shell input tap 930 794
          sleep 0.5
          continue
        fi
        if grep -Eqi 'Sudoku.com|Daily Challenge|Continue Game|All-Time Best Score|New Game' <<< "$GAME_TEXT"; then
          screen_seen=1; break
        fi
        sleep 0.7
      done
      if (( ! screen_seen )); then
        printf 'Main screen not detected; cancel.\n' >&2; exit 2
      fi
    fi
    if grep -Eqi 'Pause' <<< "$GAME_TEXT"; then
      MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$SCREEN" 'Resume')"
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
      MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game')"
      read -r X Y <<< "$MENU_POINT"
    elif [[ "$SCREEN_MODE" == 3 ]]; then
      # Prefer the OCR position; keep the calibrated point as a fallback.
      if ! MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game' 2>/dev/null)"; then
        MENU_POINT='540 2071'
      fi
      read -r X Y <<< "$MENU_POINT"
    else
      MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$SCREEN" 'New Game')"
      read -r X Y <<< "$MENU_POINT"
    fi
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.4
    MENU_SCREEN="$TMP-menu.png"
    adb -s "$SERIAL" exec-out screencap -p > "$MENU_SCREEN"
    MENU_POINT="$("$PYTHON" "$ROOT/sudoku.py" --find-text "$MENU_SCREEN" "$DIFFICULTY")"
    read -r X Y <<< "$MENU_POINT"
    adb -s "$SERIAL" shell input tap "$X" "$Y"
    sleep 0.6
    dismiss_startup_overlay
    verified=0
    for _ in 1 2 3 4 5 6; do
      if grep -Eq '0/[0-9]+' <<< "$GAME_TEXT"; then
        verified=1; break
      fi
      sleep 0.8
      adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
      GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
      if grep -Eqi 'players were able to solve|were able to solve this' <<< "$GAME_TEXT"; then
        adb -s "$SERIAL" shell input tap 540 300
        sleep 0.6
        adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
        GAME_TEXT="$(tesseract "$SCREEN" stdout --psm 11 2>/dev/null || true)"
      fi
    done
    if (( ! verified )); then
      printf 'New %s puzzle not verified; stopping before OCR/input.\n' "$DIFFICULTY" >&2; exit 2
    fi
  fi

  read -r -a BOARD_BOUNDS <<< "${SUDOKU_BOARD_BOUNDS:-14 458 1066 1510}"
  read -r -a PAD_BOUNDS <<< "${SUDOKU_PAD_BOUNDS:-58 1944 1028 2028}"
  if [[ ${#BOARD_BOUNDS[@]} -ne 4 || ${#PAD_BOUNDS[@]} -ne 4 ]]; then
    printf 'Bounds need four integers each.\n' >&2; exit 2
  fi
  dismiss_startup_overlay
  ARGS=(--image "$SCREEN" --ocr-bounds "${BOARD_BOUNDS[@]}" --bounds "${BOARD_BOUNDS[@]}" --pad-bounds "${PAD_BOUNDS[@]}" --serial "$SERIAL")
  if [[ -n "$GRID_OVERRIDE" ]]; then
    if [[ ${#GRID_OVERRIDE} -ne 81 || ! "$GRID_OVERRIDE" =~ ^[0-9]{81}$ ]]; then
      printf 'SUDOKU_GRID_OVERRIDE must be exactly 81 digits.\n' >&2; exit 2
    fi
    ARGS=(--grid "$GRID_OVERRIDE" --bounds "${BOARD_BOUNDS[@]}" --pad-bounds "${PAD_BOUNDS[@]}" --serial "$SERIAL")
  fi
  "$PYTHON" "$ROOT/sudoku.py" "${ARGS[@]}" --delay "${SUDOKU_DELAY:-0.05}" --confirm

done

# After the final puzzle the results screen is often covered by the feedback
# prompt; clear it so the phone is left in a readable state.
if [[ "$RUN_COUNT" -ge 1 && -z "$GRID_OVERRIDE" ]]; then
  # The prompt fades in a couple of seconds after the last digit, so wait first
  # and then check once instead of polling with a full-screen OCR each time.
  sleep 3
  adb -s "$SERIAL" exec-out screencap -p > "$SCREEN"
  if tesseract "$SCREEN" stdout --psm 11 2>/dev/null | grep -Eqi 'Share Your Feedback'; then
    adb -s "$SERIAL" shell input tap 930 794
    printf 'Dismissed the feedback dialog.\n'
  fi
fi
