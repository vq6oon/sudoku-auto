# sudoku-auto

Solve Sudoku from an 81-digit transcription or screenshot OCR, then optionally enter answers into Android Sudoku via ADB. scrcpy mirrors phone screen; tool drives phone through ADB.

## Requirements

- Python 3.10+
- Android Platform Tools (`adb`)
- USB debugging enabled; phone authorized
- scrcpy connected to same phone (optional for tool; useful to see/control)
- Pillow and Tesseract for OCR mode only

Check connection:

```sh
adb devices -l
```

Use `--serial` if multiple devices attached.

## Run

Take phone screenshot and locate Sudoku board bounds in original screenshot pixel coordinates:

```sh
adb exec-out screencap -p > screen.png
```

Use directly on this Sudoku layout:

```sh
./sudoku.sh
```

Use `./sudoku.sh --new-game` only from the app's Game Completed screen; it opens the difficulty menu, picks Extreme, verifies new puzzle screen, then shows dry-run before filling. It refuses to replace an active game.

The wrapper uses calibrated bounds for the tested 1080×2400 layout, captures screenshot, runs OCR and dry-run, then waits. Press Enter only after checking OCR grid, solution, and coordinates; type anything to cancel. For another screen layout, set `SUDOKU_BOARD_BOUNDS='left top right bottom'` and `SUDOKU_PAD_BOUNDS='left top right bottom'` before running. It expects horizontal 1–9 keypad.

Manual-grid dry run (81 digits, row-major, 0 = blank):

```sh
python sudoku.py --grid 530070000600195000098000060800060003400803001700020006060000280000419005000080079 --bounds LEFT TOP RIGHT BOTTOM --dry-run
```

Screenshot OCR dry run:

```sh
python sudoku.py --image screen.png --ocr-bounds LEFT TOP RIGHT BOTTOM --bounds LEFT TOP RIGHT BOTTOM --dry-run
```

`--ocr-bounds` crops board for OCR. `--bounds` defines cell tap coordinates. Verify OCR grid, solution, and every tap in dry-run before input; OCR may misread clues. OCR requires Pillow and Tesseract.

- `sudoku.sh` is interactive wrapper for Linux/macOS: captures screenshot, asks for board bounds, runs OCR dry-run, pauses for review, then offers phone input after explicit Enter confirmation. It does not auto-detect board bounds.
- Windows users can run `python sudoku.py` directly; shell wrapper needs Bash.

If app accepts keyboard digits after tapping blank cells, no `--pad-bounds` needed. If app has horizontal 1–9 number pad, add its bounds: `--pad-bounds LEFT TOP RIGHT BOTTOM`. Other keypad layouts unsupported currently.

Only after reviewing dry-run output, add `--confirm` to enable phone input. Example:

```sh
python sudoku.py --image screen.png --ocr-bounds LEFT TOP RIGHT BOTTOM --bounds LEFT TOP RIGHT BOTTOM --confirm
```

Script fills blanks row-major, leaves clues untouched. Keep Sudoku open and phone awake. Ctrl-C stops run. Verify board afterward.

## Tests

```sh
python -m unittest discover -s tests -v
```

## Limits

- OCR may misread digits; inspect recognized grid before using `--confirm`.
- Board bounds need calibration against phone screenshot pixels, not scaled scrcpy window unless same scale.
- Number-pad input only supports a horizontal 1–9 layout.
- Dry-run sends no phone input.
