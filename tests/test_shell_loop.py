"""End-to-end tests for sudoku.sh puzzle-loop navigation using fake adb/tesseract/python."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "sudoku.sh"


class Harness:
    """State machine: the screen phase drives screencap text; taps move the phase."""

    def __init__(self, root):
        self.root = Path(root)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.state_file = self.root / "state.json"
        self.calls_file = self.root / "calls.jsonl"
        self._write_tools()

    def _write_tools(self):
        adb = self.bin / "adb"
        adb.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "args = sys.argv[1:]\n"
            "sp = os.environ['H_STATE']\n"
            "cp = os.environ['H_CALLS']\n"
            "with open(cp, 'a') as f:\n"
            "    f.write(json.dumps(args) + '\\n')\n"
            "if args == ['devices']:\n"
            "    sys.stdout.write('List of devices attached\\nphone\\tdevice\\n')\n"
            "    sys.exit(0)\n"
            "st = json.load(open(sp))\n"
            "if args[-3:] == ['exec-out', 'screencap', '-p']:\n"
            "    sys.stdout.write({\n"
            "        'results': 'Game Completed Best Score Statistics New Game',\n"
            "        'menu': 'Easy Medium Hard Expert Master Extreme',\n"
            "        'board': 'Easy 0/43',\n"
            "        'main': 'Sudoku.com New Game',\n"
            "    }[st['phase']])\n"
            "    sys.exit(0)\n"
            "if args[2:4] == ['shell', 'input']:\n"
            "    tap = args[4:]\n"
            "    if tap == ['tap', '540', '2071'] or tap == ['tap', '540', '1945']:\n"
            "        st['phase'] = 'menu'\n"
            "    elif tap[0] == 'tap' and st['phase'] == 'menu':\n"
            "        st['phase'] = 'board'\n"
            "    json.dump(st, open(sp, 'w'))\n"
            "    sys.exit(0)\n"
            "sys.exit(0)\n"
        )
        adb.chmod(0o755)

        tesseract = self.bin / "tesseract"
        tesseract.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "st = json.load(open(os.environ['H_STATE']))\n"
            "print({\n"
            "    'results': 'Game Completed Best Score Statistics New Game',\n"
            "    'menu': 'Easy Medium Hard Expert Master Extreme',\n"
            "    'board': 'Easy 0/43',\n"
            "    'main': 'Sudoku.com New Game',\n"
            "}[st['phase']])\n"
        )
        tesseract.chmod(0o755)

        fake_py = self.bin / "fake-py"
        fake_py.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "args = sys.argv[1:]\n"
            "if '--find-text' in args:\n"
            "    label = args[-1]\n"
            "    sys.stdout.write({'New Game': '540 2071', 'Easy': '540 1260'}.get(label, '540 1990'))\n"
            "    sys.exit(0)\n"
            "if '--confirm' not in args:\n"
            "    sys.exit(0)\n"
            "sp = os.environ['H_STATE']\n"
            "st = json.load(open(sp))\n"
            "st['runs'] += 1\n"
            "if not st.get('never_complete'):\n"
            "    st['phase'] = 'results'\n"
            "json.dump(st, open(sp, 'w'))\n"
            "sys.stdout.write('mock sudoku.py run %d\\n' % st['runs'])\n"
        )
        fake_py.chmod(0o755)
        self.fake_py = fake_py

    def run(self, mode, answers, phase="results", never_complete=False):
        state = {"phase": phase, "runs": 0, "never_complete": never_complete}
        self.state_file.write_text(json.dumps(state))
        self.calls_file.write_text("")
        script = SCRIPT.read_text()
        script = script.replace(
            'TMP="${TMPDIR:-/tmp}/sudoku-auto-${SERIAL}"', f'TMP="{self.root}/scr"'
        )
        target = self.root / "run.sh"
        target.write_text(script)
        env = {
            **os.environ,
            "PATH": f"{self.bin}:/usr/bin:/bin",
            "SUDOKU_PYTHON": str(self.fake_py),
            "H_STATE": str(self.state_file),
            "H_CALLS": str(self.calls_file),
        }
        proc = subprocess.run(
            ["bash", str(target)], input=f"{mode}\n{answers}",
            text=True, capture_output=True, env=env, timeout=120,
        )
        return proc, json.loads(self.state_file.read_text())

    def taps(self):
        out = []
        for line in self.calls_file.read_text().splitlines():
            call = json.loads(line)
            if call[2:4] == ["shell", "input"]:
                out.append(call[4:])
        return out


class ShellLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = Harness(self.tmp.name)

    def test_mode3_loops_twice_and_picks_requested_difficulty(self):
        proc, state = self.h.run("3", "1\n2\n")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Puzzle 1/2", proc.stdout)
        self.assertIn("Puzzle 2/2", proc.stdout)
        self.assertEqual(state["runs"], 2)
        taps = self.h.taps()
        self.assertEqual(taps.count(["tap", "540", "1260"]), 2)
        self.assertEqual(taps.count(["tap", "540", "2071"]), 2)

    def test_mode2_keeps_open_puzzle_then_loops_chosen_difficulty(self):
        proc, state = self.h.run("2", "2\n1\n", phase="board")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(state["runs"], 2)
        self.assertEqual(self.h.taps().count(["tap", "540", "1260"]), 1)

    def test_invalid_count_aborts_before_any_tap(self):
        proc, state = self.h.run("1", "1\n0\n", phase="main")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("Puzzle count must be an integer from 1 to 99.", proc.stderr)
        self.assertEqual(self.h.taps(), [])
        self.assertEqual(state["runs"], 0)

    def test_missing_completion_screen_stops_before_second_puzzle(self):
        proc, state = self.h.run("3", "1\n2\n", never_complete=True)
        self.assertEqual(proc.returncode, 2)
        self.assertRegex(
            proc.stderr,
            "Completed puzzle screen not detected|Game Completed screen not detected",
        )
        self.assertEqual(state["runs"], 1)

    def test_single_run_does_not_require_completion_screen(self):
        proc, state = self.h.run("3", "1\n1\n", never_complete=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(state["runs"], 1)


if __name__ == "__main__":
    unittest.main()
