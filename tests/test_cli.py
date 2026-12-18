"""CLI smoke tests (small budgets so they run fast)."""

import io
import os
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
