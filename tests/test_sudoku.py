import unittest
from unittest.mock import patch
from types import SimpleNamespace

from sudoku import solve, tap_coordinates, number_pad_coordinate, read_grid_from_image, build_input_script, find_text_center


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


class InputScriptTests(unittest.TestCase):
    def test_batches_cell_and_keypad_taps_into_single_shell_script(self):
        puzzle = [[0] * 9 for _ in range(9)]
        answer = [[1] * 9 for _ in range(9)]
        script = build_input_script(puzzle, answer, (0, 0, 90, 90), (0, 100, 90, 110), 0)
        self.assertEqual(len(script), 6)
        self.assertEqual(script[0].count("input tap"), 32)
        self.assertIn("input tap 5 5 && input tap 5 105", script[0])
        self.assertEqual(script[-1].count("input tap"), 2)
        self.assertTrue(script[-1].endswith("input tap 85 85 && input tap 5 105"))




class OcrTextCenterTests(unittest.TestCase):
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
