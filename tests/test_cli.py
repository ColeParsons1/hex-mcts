"""CLI smoke tests (small budgets so they run fast)."""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr

from hexmcts.cli import main, cmd_play, build_parser


class CliTests(unittest.TestCase):
    def test_tournament_with_transcript(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.txt")
            out = io.StringIO()
            code = main(["tournament", "--size", "4", "--agents", "random", "mcts:100",
                         "--games", "4", "--seed", "3", "--transcript", path], out=out)
            self.assertEqual(code, 0)
            text = out.getvalue()
            self.assertIn("Wins (row agent vs column agent)", text)
            self.assertIn("first-player (red) wins", text)
            with open(path) as f:
                body = f.read()
            self.assertEqual(body.count("=== game"), 4)
            self.assertIn("winner:", body)

    def test_tournament_is_deterministic(self):
        outs = []
        for _ in range(2):
            out = io.StringIO()
            main(["tournament", "--size", "4", "--agents", "random", "mcts:50",
                  "--games", "4", "--seed", "8"], out=out)
            outs.append(out.getvalue())
        self.assertEqual(outs[0], outs[1])

    def test_selfplay_prints_transcript(self):
        out = io.StringIO()
        main(["selfplay", "--size", "4", "--red", "mcts:100", "--blue", "random"], out=out)
        self.assertIn("winner:", out.getvalue())

    def test_play_mode_scripted(self):
        args = build_parser().parse_args(["play", "--size", "3", "--playouts", "50",
                                          "--seed", "1"])
        inputs = iter(["zz", "b2", "quit"])
        out = io.StringIO()
        cmd_play(args, out, inp=lambda prompt: next(inputs))
        text = out.getvalue()
        self.assertIn("illegal move", text)
        self.assertIn("engine plays", text)

    def test_analyze_lists_moves(self):
        out = io.StringIO()
        main(["analyze", "--size", "5", "--moves", "c3, b4", "--playouts", "500",
              "--top", "3"], out=out)
        text = out.getvalue()
        self.assertIn("red to move; 500 playouts", text)
        rows = [l for l in text.splitlines() if l.startswith("  ") and "%" not in l
                and l.strip()[:1].isalpha() and l.split()[1].isdigit()]
        self.assertEqual(len(rows), 3)
        self.assertIn("<- best", rows[0])

    def test_analyze_reports_forced_block_and_finished_games(self):
        out = io.StringIO()
        main(["analyze", "--size", "4", "--moves", "a1 a2 b1 a3 c1"], out=out)
        self.assertIn("blue to move; forced block", out.getvalue())
        self.assertIn("d1 ", out.getvalue())
        out = io.StringIO()
        main(["analyze", "--size", "2", "--moves", "a1 a2 b1"], out=out)
        self.assertIn("game over: red has won", out.getvalue())


class CliValidationTests(unittest.TestCase):
    def error(self, argv):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
            main(argv, out=io.StringIO())
        self.assertEqual(ctx.exception.code, 2)
        return err.getvalue()

    def test_bad_arguments_are_usage_errors(self):
        cases = [
            (["tournament", "--size", "0"], "board size must be in 1..26"),
            (["tournament", "--size", "27"], "board size must be in 1..26"),
            (["tournament", "--games", "0"], "games must be >= 1"),
            (["tournament", "--agents", "random"], "at least two agents"),
            (["tournament", "--agents", "random", "random"], "must be unique"),
            (["tournament", "--agents", "random", "mcts:abc"], "playout count must be an integer"),
            (["tournament", "--agents", "random", "mcts:10:c=-1"], "c must be >= 0"),
            (["tournament", "--agents", "random", "mcts:10:c=x"], "c must be a number"),
            (["selfplay", "--red", "alphazero"], "unknown agent spec"),
            (["play", "--playouts", "0"], "playouts must be >= 1"),
            (["analyze", "--moves", "a1 a1"], "bad move list: cell a1 is occupied"),
            (["analyze", "--moves", "zz"], "bad move list"),
        ]
        for argv, message in cases:
            self.assertIn(message, self.error(argv), argv)

    def test_nothing_printed_before_validation(self):
        out = io.StringIO()
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["tournament", "--size", "0"], out=out)
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
