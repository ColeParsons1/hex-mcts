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

    def test_tournament_sgf_dir(self):
        from hexmcts.sgf import parse_sgf
        with tempfile.TemporaryDirectory() as d:
            target = os.path.join(d, "games")
            out = io.StringIO()
            main(["tournament", "--size", "4", "--agents", "random", "mcts:50",
                  "--games", "3", "--seed", "1", "--sgf-dir", target], out=out)
            self.assertIn("3 SGF files written to", out.getvalue())
            names = sorted(os.listdir(target))
            self.assertEqual(names, ["game001.sgf", "game002.sgf", "game003.sgf"])
            with open(os.path.join(target, "game002.sgf")) as f:
                size, moves, info = parse_sgf(f.read())
            self.assertEqual(size, 4)
            self.assertEqual(info["PB"], "mcts:50")   # colours swap each game

    def test_game_length_summary(self):
        from hexmcts.game import GameRecord, format_lengths
        recs = [GameRecord(3, "a", "b", [0, 3, 1, 4, 2], [""] * 5, 1, 0.0),
                GameRecord(3, "b", "a", [0, 1, 3, 4, 6, 7, 2], [""] * 7, 1, 0.0)]
        self.assertEqual(format_lengths(["a", "b", "c"], recs).splitlines(), [
            "game length: average 6.0 moves (shortest 5, longest 7)",
            "  a wins in 5.0 moves on average",
            "  b wins in 7.0 moves on average",
            "  c won no games"])

    def test_tournament_is_deterministic(self):
        outs = []
        for _ in range(2):
            out = io.StringIO()
            main(["tournament", "--size", "4", "--agents", "random", "mcts:50",
                  "--games", "4", "--seed", "8"], out=out)
            outs.append(out.getvalue())
        self.assertEqual(outs[0], outs[1])

    def test_parallel_tournament_matches_serial(self):
        outs = []
        for jobs in ("1", "3"):
            out = io.StringIO()
            main(["tournament", "--size", "4", "--agents", "random", "mcts:50",
                  "mcts:200", "--games", "4", "--seed", "8", "--jobs", jobs], out=out)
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

    def test_play_undo_and_hint(self):
        args = build_parser().parse_args(["play", "--size", "4", "--playouts", "100",
                                          "--seed", "1"])
        inputs = iter(["undo", "b2", "hint", "undo", "c3", "quit"])
        out = io.StringIO()
        cmd_play(args, out, inp=lambda prompt: next(inputs))
        text = out.getvalue()
        self.assertIn("nothing to undo", text)
        self.assertEqual(text.count("engine plays"), 2)
        self.assertRegex(text, r"hint: [a-d][1-4] \(")
        # After undo the board is empty again before c3 is played.
        boards = text.split("engine plays")[1]
        self.assertIn(" 2 . . . .", boards)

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

    def test_analyze_from_sgf(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "g.sgf")
            with open(path, "w") as f:
                f.write("(;FF[4]GM[11]SZ[4];B[b2];W[swap-pieces];B[c2];W[a1])")
            out = io.StringIO()
            main(["analyze", "--sgf", path, "--at", "3", "--playouts", "300",
                  "--rave", "300"], out=out)
            text = out.getvalue()
            self.assertIn("blue to move; 300 playouts", text)
            self.assertIn(" 2 . B R .", text.replace("  2", " 2"))
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit):
                main(["analyze", "--sgf", path, "--at", "9"], out=io.StringIO())
            self.assertIn("past the end of the game (4 moves)", err.getvalue())

    def test_analyze_reports_forced_block_and_finished_games(self):
        out = io.StringIO()
        main(["analyze", "--size", "4", "--moves", "a1 a2 b1 a3 c1"], out=out)
        self.assertIn("blue to move; forced block", out.getvalue())
        self.assertIn("d1 ", out.getvalue())
        out = io.StringIO()
        main(["analyze", "--size", "2", "--moves", "a1 a2 b1"], out=out)
        self.assertIn("game over: red has won", out.getvalue())

    def test_ladder_reports_rungs(self):
        out = io.StringIO()
        code = main(["ladder", "--size", "4", "--budgets", "200", "10", "--games", "4",
                     "--seed", "2"], out=out)
        text = out.getvalue()
        self.assertIn("mcts:200         vs mcts:10", text)
        self.assertEqual(code, 0 if "curve is monotone" in text else 1)

    def test_ladder_flags_a_losing_rung(self):
        from unittest import mock
        fake = [("mcts:20", "mcts:10", 3, 4), ("mcts:40", "mcts:20", 1, 4)]
        out = io.StringIO()
        with mock.patch("hexmcts.cli.budget_ladder", return_value=fake):
            code = main(["ladder", "--budgets", "10", "20", "40"], out=out)
        self.assertEqual(code, 1)
        self.assertIn("NOT monotone", out.getvalue())

    def test_ladder_needs_two_budgets(self):
        from hexmcts.game import budget_ladder
        with self.assertRaises(ValueError):
            budget_ladder([100, 100])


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
            (["tournament", "--jobs", "0"], "jobs must be >= 1"),
            (["analyze", "--sgf", "/nonexistent/x.sgf"], "cannot read"),
            (["analyze", "--sgf", "x.sgf", "--moves", "a1"], "either --moves or --sgf"),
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
