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

## One-command flow

```sh
./sudoku.sh
```

1. Choose `Main screen`, `Puzzle already open`, or `Game Completed screen`.
2. Puzzle mode resumes paused game. Active Extreme stays; active non-Extreme asks before replacing. Home mode starts a new Extreme puzzle. Completed mode opens New Game and selects Extreme.
3. OCR reads puzzle, prints solution and coordinates, then waits for Enter before filling. Type anything to cancel.

Use `./sudoku.sh --new-game` as shortcut for completed-screen mode. It refuses unexpected screens. Input delay defaults to 0.2 s per cell (`SUDOKU_DELAY=0.3 ./sudoku.sh` slows it). `SUDOKU_BOARD_BOUNDS` and `SUDOKU_PAD_BOUNDS` override calibrated 1080×2400 layout; keypad must be horizontal 1–9.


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
