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
