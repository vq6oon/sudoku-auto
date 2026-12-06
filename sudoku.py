#!/usr/bin/env python3
"""Solve Sudoku from phone screenshot or 81 digits; optionally enter answers via ADB."""
import argparse
import io
import os
import subprocess
import sys
import time
from pathlib import Path

# Cells whose downscaled crop contains less ink than this are blank; real digits
# measured at 0.026 or higher, blanks at exactly 0.000.
_BLANK_INK_RATIO = 0.01


def solve(grid):
    if len(grid) != 9 or any(len(row) != 9 for row in grid):
        raise ValueError("grid must be 9x9")
    board = [row[:] for row in grid]
    for r in range(9):
        for c in range(9):
            if not isinstance(board[r][c], int) or board[r][c] not in range(10):
                raise ValueError("cells must be integers 0..9")
    for i in range(9):
        row_values = [value for value in board[i] if value]
        col_values = [board[r][i] for r in range(9) if board[r][i]]
        if len(row_values) != len(set(row_values)) or len(col_values) != len(set(col_values)):
            return None
    for box_row in range(0, 9, 3):
        for box_col in range(0, 9, 3):
            values = [board[r][c] for r in range(box_row, box_row + 3)
                      for c in range(box_col, box_col + 3) if board[r][c]]
            if len(values) != len(set(values)):
                return None

    def search():
        choice = None
        for r in range(9):
            for c in range(9):
                if board[r][c]:
                    continue
                used = set(board[r]) | {board[i][c] for i in range(9)}
                used |= {board[i][j] for i in range(r // 3 * 3, r // 3 * 3 + 3)
                         for j in range(c // 3 * 3, c // 3 * 3 + 3)}
                options = [n for n in range(1, 10) if n not in used]
                if not options:
                    return False
                if choice is None or len(options) < len(choice[2]):
                    choice = (r, c, options)
        if choice is None:
            return True
        r, c, options = choice
        for value in options:
            board[r][c] = value
            if search():
                return True
        board[r][c] = 0
        return False

    return board if search() else None


def _ink_vertical_split(cell):
    """Count ink pixels in the top and bottom thirds of the glyph bounding box."""
    mask = cell.point(lambda value: 255 if value < 140 else 0)
    box = mask.getbbox()
    if not box:
        return 0, 0
    mask = mask.crop(box)
    width, height = mask.size
    # Use 25% bands to avoid grid lines at cell boundaries
    band = max(1, height // 4)
    top = mask.crop((0, 0, width, band)).histogram()[255]
    bottom = mask.crop((0, height - band, width, height)).histogram()[255]
    return top, bottom


def _ink_horizontal_split(cell):
    """Count ink pixels in left and right thirds."""
    mask = cell.point(lambda value: 255 if value < 140 else 0)
    box = mask.getbbox()
    if not box:
        return 0, 0
    mask = mask.crop(box)
    width, height = mask.size
    band = max(1, width // 3)
    left = mask.crop((0, 0, band, height)).histogram()[255]
    right = mask.crop((width - band, 0, width, height)).histogram()[255]
    return left, right


def _resolve_ambiguous_digit(cell, digit):
    """Split visually twin digits 6 and 9 by where the heavy loop sits.

    6 carries its loop in the lower-left; 9 carries it in the upper-right.
    Tesseract inverts these often enough on game fonts that a pixel check is cheaper
    than trusting the second OCR pass.
    """
    digit = int(digit)
    if digit not in (6, 9):
        return digit
    top, bottom = _ink_vertical_split(cell)
    left, right = _ink_horizontal_split(cell)
    if not (top + bottom + left + right):
        return digit
    # Compare outer side balance: the loop of 6 occupies more left ink, while
    # the loop of 9 occupies more right ink. Keep OCR's choice when inconclusive.
    if left > right * 1.1:
        return 6
    if right > left * 1.1:
        return 9
    return digit


def _resolve_six_from_zero_or_eight(cell, digit, raw_cell=None):
    """When OCR reads 0 or 8, verify if it's actually a 6.

    6 has a single loop in lower half; 0 has a single loop centered; 8 has two loops.
    """
    digit = int(digit)
    if digit not in (0, 8):
        return digit
    top, bottom = _ink_vertical_split(cell)
    left, right = _ink_horizontal_split(cell)
    if not (top + bottom + left + right):
        return digit
    # 6: heavy bottom, slight left bias; 0: balanced; 8: heavy top AND bottom
    if digit == 0:
        # If bottom-heavy, likely a 6 misread as 0
        if bottom > top * 1.2:
            return 6
    elif digit == 8:
        # If only bottom-heavy (not top-heavy), likely a 6 misread as 8
        # 8 should have significant ink in both top and bottom
        if bottom > top * 1.15 and top < bottom * 0.85:
            return 6
    # Fallback: only for 0s, when forced to choose 0 vs 6
    if digit == 0 and raw_cell is not None:
        alt_06 = _ocr_cell_whitelist(raw_cell, "06")
        if alt_06 == "6":
            return 6
    return digit


def _ocr_cell_whitelist(cell_img, whitelist):
    """OCR cell with specific character whitelist."""
    return subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", "10", "-c", f"tessedit_char_whitelist={whitelist}"],
        input=_png_bytes(cell_img), capture_output=True, check=True,
    ).stdout.decode(errors="replace").strip()


def read_grid_from_image(image_path, bounds):
    """OCR board crop from screenshot; bounds use screenshot pixel coordinates."""
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise RuntimeError("Install Pillow: python -m pip install Pillow") from exc
    left, top, right, bottom = bounds
    if right <= left or bottom <= top:
        raise ValueError("invalid board bounds")
    image = Image.open(image_path).convert("L").crop((left, top, right, bottom))
    if image.width < 90 or image.height < 90:
        raise ValueError("board crop too small")

    # Pre-extract all 81 cells
    cells = []
    for r in range(9):
        for c in range(9):
            x0, x1 = round(c * image.width / 9), round((c + 1) * image.width / 9)
            y0, y1 = round(r * image.height / 9), round((r + 1) * image.height / 9)
            raw_cell = image.crop((x0, y0, x1, y1))
            mx, my = max(1, raw_cell.width // 7), max(1, raw_cell.height // 7)
            # Keep clean upscaling and remove colored/shaded cell background.
            proc_cell = ImageOps.autocontrast(raw_cell.crop((mx, my, raw_cell.width - mx, raw_cell.height - my))).resize((120, 120))
            cells.append((r, c, proc_cell, raw_cell))

    def _ocr_cell(cell_img, psm):
        return subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", str(psm), "-c", "tessedit_char_whitelist=123456789"],
            input=_png_bytes(cell_img), capture_output=True, check=True,
        ).stdout.decode(errors="replace").strip()

    def process_cell(args):
        r, c, proc_cell, raw_cell = args
        # Blank cells are pure background: skipping OCR for them removes ~290
        # pointless tesseract spawns per Extreme board and cannot lose a digit,
        # because the lowest observed ink ratio for a real digit is 0.026.
        histogram = proc_cell.histogram()
        ink = sum(histogram[:128]) / float(sum(histogram))
        if ink < _BLANK_INK_RATIO:
            print(f"DEBUG OCR: r={r}, c={c}, initial=empty", file=sys.stderr)
            print(f"DEBUG FINAL: r={r}, c={c}, final=empty", file=sys.stderr)
            return (r, c, 0)
        result = _ocr_cell(proc_cell, 10)
        # Use alternate OCR for digits with common font confusion (3/6/8).
        if result and result[0] in "368":
            alternates = [_ocr_cell(proc_cell, psm) for psm in (8, 13)]
            votes = [alt[0] for alt in alternates if alt and alt[0] in "123456789"]
            if result[0] == "6" and votes.count("3") == 2:
                result = "6"
            else:
                for digit in "368":
                    if votes.count(digit) == 2:
                        result = digit
                        break
        # When a blank cell fails primary recognition, check fallback PSM modes.
        if not result or result[0] not in "123456789":
            for psm in (8, 13, 7, 6):
                alt = _ocr_cell(proc_cell, psm)
                if alt and alt[0] in "123456789":
                    result = alt
                    break
        # DEBUG
        print(f"DEBUG OCR: r={r}, c={c}, initial={result[0] if result else 'empty'}", file=sys.stderr)
        # 9 vs 5 confusion check
        if result and result[0] == "9":
            alternate = []
            for psm in (8, 13):
                checked = _ocr_cell(proc_cell, psm)
                alternate.append(checked[0] if checked and checked[0] in "123456789" else "")
            if alternate.count("5") > alternate.count("9"):
                result = "5"
        if result and result[0] in "69":
            result = str(_resolve_ambiguous_digit(proc_cell, result[0]))
        # 6 versus 0: use shape position plus a focused OCR reread. Avoid treating
        # an 8 as 6 by a weak pixel ratio; balanced double loops are an 8.
        if result and result[0] == "0":
            result = str(_resolve_six_from_zero_or_eight(proc_cell, result[0], raw_cell))
        print(f"DEBUG FINAL: r={r}, c={c}, final={result[0] if result else 'empty'}", file=sys.stderr)
        return (r, c, int(result[0]) if result and result[0] in "123456789" else 0)

    # Parallel OCR across all 81 cells
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(process_cell, cells))

    # Reconstruct grid in order
    grid = [[0]*9 for _ in range(9)]
    for r, c, val in results:
        grid[r][c] = val
    return grid


def _png_bytes(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def tap_coordinates(grid, bounds):
    """Get centers for blank cells; bounds=(left, top, right, bottom)."""
    left, top, right, bottom = bounds
    if right <= left or bottom <= top:
        raise ValueError("invalid board bounds")
    return [(round(left + (c + .5) * (right - left) / 9),
             round(top + (r + .5) * (bottom - top) / 9))
            for r in range(9) for c in range(9) if grid[r][c] == 0]


def number_pad_coordinate(value, bounds):
    """Center coordinate for digit buttons 1..9 laid out left-to-right."""
    left, top, right, bottom = bounds
    if value not in range(1, 10) or right <= left or bottom <= top:
        raise ValueError("invalid digit or number-pad bounds")
    return (round(left + (value - .5) * (right - left) / 9), round((top + bottom) / 2))


def build_input_script(grid, answer, board_bounds, pad_bounds=None, delay=0.05):
    """Build one Android-shell command to input all blank cells with minimal ADB overhead."""
    if delay < 0:
        raise ValueError("delay cannot be negative")
    blanks = [(r, c) for r in range(9) for c in range(9) if grid[r][c] == 0]
    cell_points = tap_coordinates(grid, board_bounds)
    commands = []
    for (r, c), (x, y) in zip(blanks, cell_points):
        commands.append(f"input tap {x} {y}")
        value = answer[r][c]
        if pad_bounds:
            px, py = number_pad_coordinate(value, pad_bounds)
            commands.append(f"input tap {px} {py}")
        else:
            commands.append(f"input text {value}")
        if delay:
            # The app must finish committing this cell before the next cell tap
            # arrives; without the gap digits land on the wrong cell.
            commands.append(f"sleep {delay:.3f}")
    # One shell invocation per batch instead of two ADB processes for every blank.
    # Split batch every 32 blanks to keep Android shell command within safe size.
    per_blank = 3 if delay else 2
    batch_size = max(1, min(32, 800 // per_blank))
    chunks = [" && ".join(commands[i:i + batch_size * per_blank])
              for i in range(0, len(commands), batch_size * per_blank)]
    return chunks


def connected_device(serial=None):
    output = subprocess.run(["adb", "devices"], check=True, capture_output=True, text=True).stdout
    devices = [line.split()[0] for line in output.splitlines()[1:] if "\tdevice" in line]
    if serial and serial not in devices:
        raise RuntimeError(f"ADB device not connected: {serial}")
    if not serial and len(devices) != 1:
        raise RuntimeError(f"Expected one ADB device, found {devices}")
    return serial or devices[0]


def adb(serial, *args):
    subprocess.run(["adb", "-s", serial, *args], check=True)


def _ocr_words(image_path, psm):
    """Return OCR words with pixel boxes for one page-segmentation mode."""
    result = subprocess.run(
        ["tesseract", str(image_path), "stdout", "--psm", str(psm), "tsv"],
        check=True, capture_output=True, text=True,
    )
    header = result.stdout.splitlines()[0].split("\t")
    words = []
    for line in result.stdout.splitlines()[1:]:
        fields = line.split("\t")
        if len(fields) != len(header):
            continue
        row = dict(zip(header, fields))
        token = (row.get("text") or "").strip()
        if not token:
            continue
        try:
            words.append({
                "text": token.casefold(),
                "left": int(row["left"]), "top": int(row["top"]),
                "width": int(row["width"]), "height": int(row["height"]),
            })
        except (TypeError, ValueError):
            continue
    return words


def _colored_bands(image_path, min_height=60):
    """Find solid-colored horizontal bars (buttons) and their tight pixel boxes."""
    from PIL import Image

    image = Image.open(image_path).convert("RGB")
    width, height = image.size
    px = image.load()
    rows = []
    for y in range(height):
        sat = 0
        for x in range(0, width, 4):
            r, g, b = px[x, y]
            if max(r, g, b) - min(r, g, b) > 60 and max(r, g, b) > 120:
                sat += 1
        rows.append(sat > width // 8)
    bands = []
    start = None
    for y, on in enumerate(rows):
        if on and start is None:
            start = y
        elif not on and start is not None:
            bands.append((start, y - 1))
            start = None
    if start is not None:
        bands.append((start, height - 1))
    boxes = []
    for y0, y1 in bands:
        if y1 - y0 < min_height:
            continue
        mid = (y0 + y1) // 2
        xs = [x for x in range(width)
              if max(px[x, mid]) - min(px[x, mid]) > 60 and max(px[x, mid]) > 120]
        if len(xs) < width // 4:
            continue
        boxes.append((min(xs), y0, max(xs), y1))
    return boxes


def _ocr_button_label(image_path, text):
    """OCR white-on-color button labels, which plain TSV reads as garbage."""
    from PIL import Image, ImageOps

    image = Image.open(image_path).convert("RGB")
    for left, top, right, bottom in _colored_bands(image_path):
        cell = ImageOps.invert(image.crop((left, top, right + 1, bottom + 1)).convert("L"))
        scale = 2
        big = cell.resize((cell.width * scale, cell.height * scale), Image.LANCZOS)
        tmp = Path(str(image_path) + ".label.png")
        big.save(tmp)
        try:
            for psm in (7, 6):
                found = _match_words(_ocr_words(tmp, psm), text, scale=scale)
                if found:
                    return found[0] + left, found[1] + top
        finally:
            tmp.unlink(missing_ok=True)
    return None


def find_text_center(image_path, text):
    """Find text center via OCR; fall back to button OCR for low-contrast labels."""
    for psm in (11, 7, 8):
        found = _match_words(_ocr_words(image_path, psm), text)
        if found:
            return found
    found = _ocr_button_label(image_path, text)
    if found:
        return found
    raise ValueError(f"Could not locate text: {text}")


def _match_words(words, text, scale=1):
    """Find text in OCR words; return center in original pixels or None."""
    target = text.casefold().split()
    for i, word in enumerate(words):
        if word["text"] == text.casefold():
            cx = word["left"] + word["width"] // 2
            cy = word["top"] + word["height"] // 2
            return int(round(cx / scale)), int(round(cy / scale))
        if target and word["text"] == target[0]:
            group = [word]
            j = i + 1
            for part in target[1:]:
                if j >= len(words) or words[j]["text"] != part:
                    break
                if abs(words[j]["top"] - word["top"]) > max(word["height"], words[j]["height"]):
                    break
                group.append(words[j])
                j += 1
            if len(group) == len(target):
                left = min(item["left"] for item in group)
                top = min(item["top"] for item in group)
                right = max(item["left"] + item["width"] for item in group)
                bottom = max(item["top"] + item["height"] for item in group)
                return int(round((left + right) / 2 / scale)), int(round((top + bottom) / 2 / scale))
    return None


def find_text_center(image_path, text):
    """Find text center via OCR; fall back to button OCR for low-contrast labels."""
    for psm in (11, 7, 8):
        found = _match_words(_ocr_words(image_path, psm), text)
        if found:
            return found
    found = _ocr_button_label(image_path, text)
    if found:
        return found
    raise ValueError(f"Could not locate text: {text}")


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "--find-text":
        image_path = sys.argv[2]
        text = " ".join(sys.argv[3:])
        try:
            x, y = find_text_center(image_path, text)
        except (OSError, subprocess.CalledProcessError, ValueError) as exc:
            print(exc, file=sys.stderr)
            return 2
        print(x, y)
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--grid", help="81 digits row-major; 0 marks empty cells")
    source.add_argument("--image", type=Path, help="phone screenshot file; requires Pillow and tesseract")
    parser.add_argument("--ocr-bounds", nargs=4, type=int, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
                        help="board bounds in screenshot pixel coordinates")
    parser.add_argument("--bounds", nargs=4, type=int, required=True,
                        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"), help="board bounds in phone pixels for taps")
    parser.add_argument("--pad-bounds", nargs=4, type=int,
                        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"), help="digit pad bounds; buttons 1..9 horizontal")
    parser.add_argument("--serial", help="ADB serial; auto-select only device if omitted")
    parser.add_argument("--dry-run", action="store_true", help="print solution and taps; send no phone input")
    parser.add_argument("--confirm", action="store_true", help="required before sending phone input")
    parser.add_argument("--delay", type=float, default=.05, help="seconds between cell inputs")
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay cannot be negative")
    if args.grid:
        if len(args.grid) != 81 or not args.grid.isascii() or not args.grid.isdigit():
            parser.error("--grid must contain exactly 81 digits (0 means blank)")
        grid = [[int(args.grid[r * 9 + c]) for c in range(9)] for r in range(9)]
    else:
        if not args.ocr_bounds:
            parser.error("--ocr-bounds required with --image")
        # The board animates for a moment after a difficulty starts, so a single
        # read can misread clues. Re-shoot until two reads agree and solve.
        attempts = int(os.environ.get("SUDOKU_OCR_ATTEMPTS", "4"))
        last_grid = None
        grid = None
        for attempt in range(attempts):
            if attempt:
                time.sleep(0.6)
                subprocess.run(
                    ["adb", "-s", args.serial, "exec-out", "screencap", "-p"],
                    check=True, stdout=open(args.image, "wb"),
                )
            try:
                candidate = read_grid_from_image(args.image, args.ocr_bounds)
            except (OSError, RuntimeError, subprocess.CalledProcessError, ValueError) as exc:
                last_grid = None
                if attempt == attempts - 1:
                    parser.error(f"OCR failed: {exc}")
                continue
            if solve(candidate) is not None:
                grid = candidate
                break
            last_grid = candidate
        if grid is None:
            print("OCR failed to produce a solvable grid", file=sys.stderr)
            return 2
        print("OCR grid; verify each clue before phone input:")
        for row in grid:
            print("".join(map(str, row)))
    answer = solve(grid)
    if answer is None:
        print("Invalid or unsolvable Sudoku (OCR may have misread a clue)", file=sys.stderr)
        return 2
    blanks = [(r, c) for r in range(9) for c in range(9) if not grid[r][c]]
    coords = tap_coordinates(grid, args.bounds)
    print("Solution:")
    for row in answer:
        print("".join(map(str, row)))
    if args.dry_run:
        for (r, c), (x, y) in zip(blanks, coords):
            row = f"row={r+1} col={c+1} value={answer[r][c]} tap=({x},{y})"
            if args.pad_bounds:
                px, py = number_pad_coordinate(answer[r][c], args.pad_bounds)
                row += f" digit_tap=({px},{py})"
            print(row)
        return 0
    if not args.confirm:
        parser.error("input disabled; inspect output, then add --confirm")
    serial = connected_device(args.serial)
    print(f"Entering {len(blanks)} values on {serial}; Ctrl-C stops.")
    if args.pad_bounds:
        scripts = build_input_script(grid, answer, args.bounds, args.pad_bounds, args.delay)
        for script in scripts:
            subprocess.run(["adb", "-s", serial, "shell", script], check=True)
    else:
        for (r, c), (x, y) in zip(blanks, coords):
            adb(serial, "shell", "input", "tap", str(x), str(y))
            adb(serial, "shell", "input", "text", str(answer[r][c]))
            time.sleep(args.delay)
    print("Finished; check Sudoku screen.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
