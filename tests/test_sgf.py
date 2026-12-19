"""SGF export and import."""

import io
import os
import tempfile
import unittest

from hexmcts.board import HexBoard, RED, BLUE, SWAP
from hexmcts.cli import main
from hexmcts.sgf import game_to_sgf, parse_sgf


class SgfTests(unittest.TestCase):
    def test_export_format(self):
        text = game_to_sgf(5, [12, SWAP, 7], "mcts:500", "mcts:2000", RED, swap=True)
        self.assertEqual(
            text,
            "(;FF[4]GM[11]SZ[5]AP[hex-mcts]PB[mcts:500]PW[mcts:2000]RE[B+]"
            "C[swap rule on];B[c3];W[swap-pieces];B[c2])\n")

    def test_round_trip(self):
        moves = [12, 7, 13, 8, 14]
        size, back, info = parse_sgf(game_to_sgf(5, moves, winner=BLUE))
        self.assertEqual((size, back), (5, moves))
        self.assertEqual(info["RE"], "W+")

    def test_escaped_values_and_semicolons(self):
        text = game_to_sgf(3, [0], "a]b\\c;d", "x")
        size, moves, info = parse_sgf(text)
        self.assertEqual(info["PB"], "a]b\\c;d")
        self.assertEqual(moves, [0])

    def test_reads_hexgui_style_files(self):
        text = "(;AP[HexGui:0.9]FF[4]GM[11]SZ[7]\n;B[d4]\n;W[swap-sides]\n;B[c3])"
        size, moves, _ = parse_sgf(text)
        self.assertEqual(size, 7)
        self.assertEqual(moves, [24, SWAP, 16])

    def test_rejects_bad_files(self):
        for bad in ("hello", "(;GM[1]SZ[19];B[dd])", "(;GM[11]SZ[5];B[z9])",
                    "(;GM[11]SZ[5];W[a1])"):
            with self.assertRaises(ValueError, msg=bad):
                parse_sgf(bad)

    def test_selfplay_writes_replayable_sgf(self):
        path = os.path.join(tempfile.mkdtemp(), "g.sgf")
        out = io.StringIO()
        main(["selfplay", "--size", "4", "--red", "mcts:100", "--blue", "random",
              "--seed", "2", "--sgf", path], out=out)
        with open(path) as f:
            size, moves, info = parse_sgf(f.read())
        board = HexBoard.from_moves(size, moves)
        self.assertEqual(info["RE"], "B+" if board.winner == RED else "W+")


if __name__ == "__main__":
    unittest.main()
