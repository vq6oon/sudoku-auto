# sudoku-auto

Solve Sudoku from an 81-digit transcription or screenshot OCR, then optionally enter answers into Android Sudoku via ADB. `scrcpy` is optional for mirroring.

## Requirements

- Python 3.10+
- Android Platform Tools (`adb`)
- USB debugging enabled; phone authorized
- `scrcpy` for optional mirroring
- Pillow and Tesseract for screenshot OCR

Check connection:

```sh
adb devices -l
```

Use `--serial` if multiple devices are attached.

## Solve a puzzle from the phone

```sh
./sudoku.sh
```

Choose one of the displayed screen modes. Modes 1 and 3 prompt for difficulty (Easy–Extreme) and puzzle count (1–99). Mode 2 solves the open puzzle first; looping also prompts for a difficulty for subsequent puzzles. The script resumes paused games, checks for completion between rounds, and stops if the expected results screen is absent. `./sudoku.sh --new-game` starts the loop from the completed-game screen.

The wrapper uses the calibrated 1080×2400 layout by default. Override it when the phone resolution or UI layout differs:

```sh
SUDOKU_BOARD_BOUNDS="LEFT TOP RIGHT BOTTOM" \
SUDOKU_PAD_BOUNDS="LEFT TOP RIGHT BOTTOM" ./sudoku.sh
```

`SUDOKU_DELAY` controls the seconds between cell inputs (default: 0.2). Increase it if the phone misses taps. The keypad must have horizontal buttons 1–9.

## Manual puzzle input

Enter an 81-digit row-major grid; use `0` for blanks:

```sh
python3 sudoku.py --grid 530070000600195000098000060800060003400803001700020006060000280000419005000080079 --bounds LEFT TOP RIGHT BOTTOM --dry-run
```

For a screenshot, specify the board bounds in screenshot pixels:

```sh
python3 sudoku.py --image screen.png --ocr-bounds LEFT TOP RIGHT BOTTOM --bounds LEFT TOP RIGHT BOTTOM --dry-run
```

`--ocr-bounds` crops the board for OCR; `--bounds` sets phone tap coordinates. OCR checks ambiguous digits such as 3/6/8 using alternate Tesseract modes. Review the recognized grid and solution before allowing phone input. Use `--confirm` only after checking the preview:

```sh
python3 sudoku.py --image screen.png --ocr-bounds LEFT TOP RIGHT BOTTOM --bounds LEFT TOP RIGHT BOTTOM --confirm
```

`--dry-run` sends no phone input. The wrapper's phone-input mode is automatic after choosing the screen mode; use manual `--dry-run` first if you want to inspect without entering answers. The script fills blanks row-major and preserves clues. Keep the game open and the phone awake; Ctrl-C stops input.

On Windows, run `python sudoku.py` directly; `sudoku.sh` requires Bash. ADB input requires an authorized connected device.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

## Limits

- OCR can still misread clues; verify the grid before `--confirm`.
- Board bounds must use screenshot/device pixels, not a scaled scrcpy window unless the scale matches.
- `--pad-bounds` supports only horizontal number pads with digits 1–9.
- Phone input is irreversible for the current puzzle state; inspect the grid and solution first.
