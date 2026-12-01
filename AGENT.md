# AGENT.md

## Project

`sudoku-auto` reads a Sudoku board from a screenshot or manual 81-digit string, solves it, and can enter answers into an Android Sudoku app through ADB. `scrcpy` is optional for mirroring; ADB does input and screenshots.

## Requirements

- Python 3.10+
- `adb` from Android Platform Tools
- Pillow and Tesseract only for screenshot OCR (`--image`)
- Authorized Android device with USB debugging for phone input

## Safety

- Always run `--dry-run` first. Check OCR grid, solution, board bounds, keypad bounds, and tap coordinates before input.
- Do not use `--confirm` until puzzle clues and tap layout are verified. OCR can misread clues.
- Never assume keypad layout. `--pad-bounds` supports horizontal buttons 1–9 only.
- Do not target an ambiguous device; pass `--serial` when multiple ADB devices are attached.
- Preserve given clues. Script should only enter blank cells.

## Development

Run tests:

```sh
python3 -m unittest discover -s tests -v
```

Compile-check:

```sh
python -m py_compile sudoku.py tests/test_sudoku.py
```

Tests cover solver, invalid clues, OCR on synthetic image, and screen coordinate calculation. Keep tests independent of a real phone; use dry-run or controlled synthetic screenshots for integration checks.

## Conventions

- Keep runtime dependencies minimal; OCR dependencies load lazily.
- Test behavior before implementation changes.
- Update README when CLI behavior, dependencies, or platform requirements change.
- Do not commit screenshots, credentials, device identifiers, or generated caches.
- Verify staged diff with `git diff --cached --check` and `git diff --cached` before commit/push.
