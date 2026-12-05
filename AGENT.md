# sudoku-auto

## Project

`sudoku-auto` reads Sudoku from screenshots or an 81-digit string, solves it, and can enter answers into an Android Sudoku app through ADB. `scrcpy` is optional for mirroring.

## Requirements

- Python 3.10+
- `adb` from Android Platform Tools
- Pillow and Tesseract for screenshot OCR (`--image`)
- An authorized Android device with USB debugging for phone input

## Safety

- Prefer a manual `--dry-run` first. Inspect OCR clues, the solution, board bounds, keypad bounds, and tap coordinates before phone input.
- `sudoku.sh` screen mode 2 reads and enters the currently open puzzle directly after you choose it. Verify the selected screen and game state before continuing.
- Modes 1 and 3 prompt for difficulty and a puzzle count (1–99). Mode 2 uses the active puzzle first; if looping, choose the difficulty for later puzzles.
- Looping stops if the app does not show a completed-game screen before the next round; it will not assume the prior puzzle finished.
- Do not use `--confirm` until clues and tap layout are checked; OCR can misread digits.
- `--pad-bounds` supports only horizontal keypad buttons 1–9. Do not assume other keypad layouts.
- Pass `--serial` when more than one ADB device is attached.
- Preserve given clues; only enter blanks.

## `sudoku.sh` workflow

Run `./sudoku.sh` and choose a screen mode. Modes 1 and 3 then ask for difficulty (Easy through Extreme) and a puzzle count (1–99). Mode 2 solves the open puzzle first; for loops, choose a difficulty for subsequent puzzles. The wrapper checks completion before starting each next puzzle and stops if the results screen is not detected. `./sudoku.sh --new-game` starts from a completed-game screen.

The wrapper uses calibrated 1080×2400 board and keypad bounds by default. Override them with `SUDOKU_BOARD_BOUNDS` and `SUDOKU_PAD_BOUNDS`. `SUDOKU_DELAY` sets the seconds between cell inputs (wrapper default: 0.2). The Python CLI's default delay is 0.05 seconds.

The wrapper requires Bash, `adb`, Tesseract, Pillow, and the configured Python environment. Direct CLI use is available with `python3 sudoku.py`.

## Development

Run tests:

```sh
python3 -m unittest discover -s tests -v
```

Compile-check:

```sh
python3 -m py_compile sudoku.py tests/test_sudoku.py
bash -n sudoku.sh
```

Tests cover the solver, invalid clues, synthetic OCR including 6/8 and 3/6 confusion, and screen-coordinate calculations. Keep tests independent of a real phone; use synthetic boards and dry-run paths for offline checks.

## Conventions

- Keep runtime dependencies minimal; load OCR libraries only where required.
- Write a regression test before behavior changes.
- Update README when CLI behavior, dependencies, or platform requirements change.
- Do not commit credentials, device identifiers, or generated caches.
- Review `git diff --check` and staged changes before commit.
