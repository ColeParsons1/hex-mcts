"""Swap (pie) rule."""

import io
import unittest

from hexmcts.board import HexBoard, IllegalMove, RED, BLUE, EMPTY, SWAP, cell_name, parse_cell
from hexmcts.cli import main
from hexmcts.game import RandomPlayer, MCTSPlayer, play_game
from hexmcts.mcts import MCTS


class SwapBoardTests(unittest.TestCase):
    def test_swap_only_when_enabled_and_on_blues_first_move(self):
        b = HexBoard(5)
        b.play(7)
        self.assertNotIn(SWAP, b.legal_moves())
        with self.assertRaises(IllegalMove):
            b.play(SWAP)
        b = HexBoard(5, swap=True)
        self.assertNotIn(SWAP, b.legal_moves())      # nothing to swap yet
        b.play(7)
        self.assertIn(SWAP, b.legal_moves())
        b.play(12)
        self.assertNotIn(SWAP, b.legal_moves())      # too late
        with self.assertRaises(IllegalMove):
            b.play(SWAP)

    def test_swap_mirrors_the_stone_and_passes_the_move_back(self):
        b = HexBoard(5, swap=True)
        b.play(parse_cell(5, "d2"))                 # row 2, column d
        b.play(SWAP)
        self.assertEqual(b.cells[parse_cell(5, "d2")], EMPTY)
        self.assertEqual(b.cells[parse_cell(5, "b4")], BLUE)  # (r, c) -> (c, r)
        self.assertEqual(b.to_move, RED)
        self.assertEqual(b.moves, [parse_cell(5, "d2"), SWAP])

    def test_swapped_stone_joins_blue_chains(self):
        # Red opens a1; after the swap Blue owns a1 and completes a1..a3.
        b = HexBoard(3, swap=True)
        b.play(0)            # red a1 -> becomes blue a1
        b.play(SWAP)
        b.play(2)            # red c1
        b.play(3)            # blue a2
        b.play(5)            # red c2
        self.assertEqual(b.play(6), BLUE)  # blue a3 connects top to bottom

    def test_names_and_parsing(self):
        self.assertEqual(cell_name(5, SWAP), "swap")
        self.assertEqual(parse_cell(5, " Swap "), SWAP)

    def test_copy_and_replay_keep_the_rule(self):
        b = HexBoard.from_moves(4, [6, SWAP, 5], swap=True)   # c2 swapped to b3
        self.assertEqual(b.cells[6], EMPTY)
        self.assertEqual(b.cells[9], BLUE)
        self.assertEqual(b.cells[5], RED)
        self.assertTrue(b.copy().swap)


class SwapSearchTests(unittest.TestCase):
    def test_root_search_may_choose_swap(self):
        b = HexBoard(5, swap=True)
        b.play(12)           # the centre: an opening Blue should take over
        r = MCTS(iterations=2000, seed=1).search(b)
        self.assertIn(SWAP, [m for m, _, _ in r.children])
        self.assertEqual(r.move, SWAP)

    def test_opening_search_considers_blue_swap(self):
        # From the empty board, Red's candidate openings get SWAP replies.
        b = HexBoard(4, swap=True)
        engine = MCTS(iterations=400, seed=2)
        r = engine.search(b)
        self.assertIn(r.move, range(16))

    def test_full_games_with_swap(self):
        for seed in range(4):
            rec = play_game(MCTSPlayer(100, seed=seed), RandomPlayer(seed), 4, swap=True)
            self.assertIn(rec.winner, (RED, BLUE))
            self.assertTrue(rec.transcript().startswith("4x4 Hex (swap rule)"))
            rec.final_board()   # the move list replays

    def test_cli_selfplay_with_swap(self):
        out = io.StringIO()
        main(["selfplay", "--size", "5", "--red", "mcts:300", "--blue", "mcts:2000",
              "--seed", "3", "--swap"], out=out)
        text = out.getvalue()
        self.assertIn("(swap rule)", text)
        self.assertIn("winner:", text)


if __name__ == "__main__":
    unittest.main()
