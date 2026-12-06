import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from sudoku import (
    solve, tap_coordinates, number_pad_coordinate, read_grid_from_image,
    build_input_script, find_text_center, _resolve_ambiguous_digit, _png_bytes,
)


class SolverTests(unittest.TestCase):
    def test_solves_standard_puzzle_without_mutating_input(self):
        puzzle = [
            [5, 3, 0, 0, 7, 0, 0, 0, 0],
            [6, 0, 0, 1, 9, 5, 0, 0, 0],
            [0, 9, 8, 0, 0, 0, 0, 6, 0],
            [8, 0, 0, 0, 6, 0, 0, 0, 3],
            [4, 0, 0, 8, 0, 3, 0, 0, 1],
            [7, 0, 0, 0, 2, 0, 0, 0, 6],
            [0, 6, 0, 0, 0, 0, 2, 8, 0],
            [0, 0, 0, 4, 1, 9, 0, 0, 5],
            [0, 0, 0, 0, 8, 0, 0, 7, 9],
        ]
        original = [row[:] for row in puzzle]
        solution = solve(puzzle)
        self.assertIsNotNone(solution)
        self.assertEqual(puzzle, original)
        self.assertEqual(solution[0], [5, 3, 4, 6, 7, 8, 9, 1, 2])
        self.assertTrue(all(set(row) == set(range(1, 10)) for row in solution))

    def test_rejects_duplicate_clues_in_same_row_across_boxes(self):
        puzzle = [[0] * 9 for _ in range(9)]
        puzzle[0][0] = puzzle[0][4] = 4
        self.assertIsNone(solve(puzzle))

    def test_rejects_duplicate_clues_in_same_column_across_boxes(self):
        puzzle = [[0] * 9 for _ in range(9)]
        puzzle[0][0] = puzzle[4][0] = 7
        self.assertIsNone(solve(puzzle))


class CoordinateTests(unittest.TestCase):
    def test_returns_centers_of_empty_cells_only(self):
        puzzle = [[0] * 9 for _ in range(9)]
        puzzle[0][0] = 1
        taps = tap_coordinates(puzzle, (100, 200, 550, 650))
        self.assertEqual(taps[0], (175, 225))
        self.assertNotIn((125, 225), taps)
        self.assertEqual(len(taps), 80)

    def test_ocr_reads_clues_from_synthetic_board_crop(self):
        from PIL import Image, ImageDraw, ImageFont
        from pathlib import Path
        from tempfile import TemporaryDirectory

        image = Image.new("L", (900, 900), 255)
        draw = ImageDraw.Draw(image)
        for line in range(10):
            pos = line * 100
            width = 5 if line % 3 == 0 else 2
            draw.line((pos, 0, pos, 899), fill=0, width=width)
            draw.line((0, pos, 899, pos), fill=0, width=width)
        font = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Regular.ttf", 60)
        draw.text((20, 15), "5", font=font, fill=0)
        draw.text((420, 15), "7", font=font, fill=0)
        draw.text((820, 815), "9", font=font, fill=0)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.png"
            image.save(path)
            grid = read_grid_from_image(path, (0, 0, 900, 900))
        self.assertEqual(grid[0][0], 5)
        self.assertEqual(grid[0][4], 7)
        self.assertEqual(grid[8][8], 9)
        self.assertEqual(grid[0][1], 0)

    def test_digit_pad_coordinate_maps_digits_left_to_right(self):
        bounds = (100, 200, 550, 300)
        self.assertEqual(number_pad_coordinate(1, bounds), (125, 250))
        self.assertEqual(number_pad_coordinate(9, bounds), (525, 250))


def synthetic_board(digits):
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("L", (900, 900), 255)
    font = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Regular.ttf", 60)
    draw = ImageDraw.Draw(image)
    for row, col, digit in digits:
        draw.text((col * 100 + 20, row * 100 + 15), str(digit), font=font, fill=0)
    return image


def processed_cell_bytes(image, row, col):
    import io
    from PIL import ImageOps

    x0, x1 = round(col * image.width / 9), round((col + 1) * image.width / 9)
    y0, y1 = round(row * image.height / 9), round((row + 1) * image.height / 9)
    raw = image.crop((x0, y0, x1, y1))
    mx, my = max(1, raw.width // 7), max(1, raw.height // 7)
    cell = ImageOps.autocontrast(raw.crop((mx, my, raw.width - mx, raw.height - my))).resize((120, 120))
    stream = io.BytesIO()
    cell.save(stream, format="PNG")
    return stream.getvalue()


class ScreenshotOcrTests(unittest.TestCase):
    def test_reads_six_and_nine_from_synthetic_board(self):
        from tempfile import TemporaryDirectory

        image = synthetic_board(((2, 7, 6), (6, 4, 9)))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.png"
            image.save(path)
            grid = read_grid_from_image(path, (0, 0, 900, 900))
        self.assertEqual(grid[2][7], 6)
        self.assertEqual(grid[6][4], 9)
        self.assertEqual(sum(value != 0 for row in grid for value in row), 2)

    def test_psm_consensus_corrects_six_misread_as_eight(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch

        image = synthetic_board(((2, 7, 6),))
        target_bytes = processed_cell_bytes(image, 2, 7)
        calls = []

        def ocr(command, **kwargs):
            psm = command[command.index("--psm") + 1]
            if kwargs.get("input") == target_bytes:
                calls.append(psm)
                return SimpleNamespace(stdout={"10": b"8", "8": b"6", "13": b"6"}[psm])
            return SimpleNamespace(stdout=b"")

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.png"
            image.save(path)
            with patch("sudoku.subprocess.run", side_effect=ocr):
                grid = read_grid_from_image(path, (0, 0, 900, 900))
        self.assertEqual(grid[2][7], 6)
        self.assertEqual(calls, ["10", "8", "13"])

    def test_psm_consensus_corrects_six_misread_as_three(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch

        image = synthetic_board(((4, 7, 6),))
        target_bytes = processed_cell_bytes(image, 4, 7)

        def ocr(command, **kwargs):
            psm = command[command.index("--psm") + 1]
            if kwargs.get("input") == target_bytes:
                return SimpleNamespace(stdout={"10": b"3", "8": b"6", "13": b"6"}[psm])
            return SimpleNamespace(stdout=b"")

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.png"
            image.save(path)
            with patch("sudoku.subprocess.run", side_effect=ocr):
                grid = read_grid_from_image(path, (0, 0, 900, 900))
        self.assertEqual(grid[4][7], 6)

    def test_blank_cells_skip_ocr_entirely(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch

        image = synthetic_board(())  # 81 empty cells
        calls = []

        def ocr(command, **kwargs):
            calls.append(command)
            return SimpleNamespace(stdout=b"")

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.png"
            image.save(path)
            with patch("sudoku.subprocess.run", side_effect=ocr):
                with patch("builtins.print"):
                    grid = read_grid_from_image(path, (0, 0, 900, 900))
        self.assertEqual([row for row in grid], [[0] * 9 for _ in range(9)])
        self.assertEqual(calls, [], f"blank cells still invoked OCR: {len(calls)} calls")

    def test_ocr_uses_bounded_parallel_workers(self):
        from concurrent.futures import ThreadPoolExecutor
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch

        image = synthetic_board(())
        executor = ThreadPoolExecutor(max_workers=1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.png"
            image.save(path)
            with patch("concurrent.futures.ThreadPoolExecutor", return_value=executor) as pool:
                with patch("sudoku.subprocess.run", return_value=SimpleNamespace(stdout=b"")):
                    with patch("builtins.print"):
                        read_grid_from_image(path, (0, 0, 900, 900))
        self.assertEqual(pool.call_args.kwargs["max_workers"], 2)

    def test_classifier_splits_six_from_nine_by_ink_position(self):
        from PIL import Image, ImageDraw, ImageFont

        font = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Regular.ttf", 100)
        for digit in "69":
            cell = Image.new("L", (120, 120), 255)
            ImageDraw.Draw(cell).text((30, 5), digit, font=font, fill=0)
            wrong = "9" if digit == "6" else "6"
            self.assertEqual(_resolve_ambiguous_digit(cell, wrong), int(digit))


class InputScriptTests(unittest.TestCase):
    def test_batches_cell_and_keypad_taps_into_single_shell_script(self):
        puzzle = [[0] * 9 for _ in range(9)]
        answer = [[1] * 9 for _ in range(9)]
        script = build_input_script(puzzle, answer, (0, 0, 90, 90), (0, 100, 90, 110), 0)
        self.assertEqual(len(script), 3)
        self.assertEqual(script[0].count("input tap"), 64)
        self.assertIn("input tap 5 5 && input tap 5 105", script[0])
        self.assertEqual(script[-1].count("input tap"), 34)
        self.assertTrue(script[-1].endswith("input tap 85 85 && input tap 5 105"))




class OcrTextCenterTests(unittest.TestCase):
    def test_shell_mode_options_and_count_validation(self):
        from pathlib import Path
        import os
        import subprocess
        import tempfile

        script = Path(__file__).resolve().parents[1] / "sudoku.sh"
        with tempfile.TemporaryDirectory() as tmp:
            fakebin = Path(tmp) / "bin"
            fakebin.mkdir()
            for command in ("adb", "tesseract"):
                stub = fakebin / command
                if command == "adb":
                    stub.write_text("#!/usr/bin/env bash\nif [[ \"$1\" == devices ]]; then printf 'List of devices attached\\nphone\tdevice\\n'; else exit 0; fi\n")
                else:
                    stub.write_text("#!/usr/bin/env bash\nexit 0\n")
                stub.chmod(0o755)

            invalid = subprocess.run(
                ["bash", str(script)],
                input="1\n1\n0\n",
                text=True,
                capture_output=True,
                env={**os.environ, "PATH": f"{fakebin}:/usr/bin:/bin", "TMPDIR": tmp},
            )
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("Puzzle count must be an integer from 1 to 99.", invalid.stderr)

    @patch("sudoku.subprocess.run")
    def test_ocr_tsv_malformed_multiline_text_does_not_hide_later_words(self, run):
        from sudoku import _ocr_words

        header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        malformed = "5\t1\t3\t1\t1\t2\t667\t37\t36\t33\t36\tbad\ntext\twith\textra\tcolumns\n"
        valid = "5\t1\t9\t1\t1\t1\t440\t2049\t203\t41\t89.1\tExtreme\n"
        run.return_value = SimpleNamespace(stdout=header + malformed + valid)
        words = _ocr_words("screen.png", 11)
        self.assertIn("extreme", [word["text"] for word in words])

    @patch("sudoku.subprocess.run")
    def test_finds_two_word_button_when_tesseract_splits_words(self, run):
        run.return_value = SimpleNamespace(stdout=(
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t419\t1928\t99\t35\t90\tNew\n"
            "5\t1\t1\t1\t1\t2\t532\t1927\t131\t36\t90\tGame\n"
        ))
        self.assertEqual(find_text_center("screen.png", "New Game"), (541, 1945))

    @patch("sudoku.subprocess.run")
    def test_finds_single_word_extreme_button(self, run):
        run.return_value = SimpleNamespace(stdout=(
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t440\t2048\t203\t42\t90\tExtreme\n"
        ))
        self.assertEqual(find_text_center("screen.png", "Extreme"), (541, 2069))

    def test_finds_white_label_on_solid_button_after_upscale(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PIL import Image

        src = Path("/home/vq6oon/.hermes/cache/scratch/now.png")
        if not src.exists():
            self.skipTest("reference screenshot missing")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.png"
            # Keep the real results screen so OCR runs against the actual pixels.
            Image.open(src).save(path)
            x, y = find_text_center(path, "New Game")
        self.assertTrue(430 < x < 650, x)
        self.assertTrue(1700 < y < 2000, y)
