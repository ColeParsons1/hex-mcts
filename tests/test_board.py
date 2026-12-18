"""Board rules: geometry, legality and union-find win detection."""

import random
import unittest

from hexmcts.board import (
    HexBoard, IllegalMove, EMPTY, RED, BLUE, neighbor_table,
    full_board_winner, parse_cell, cell_name,
)


class GeometryTests(unittest.TestCase):
    def test_neighbor_counts(self):
        n = 5
        table = neighbor_table(n)
        self.assertEqual(len(table[0]), 2)            # acute corner a1
        self.assertEqual(len(table[n - 1]), 3)        # obtuse corner e1
        self.assertEqual(len(table[2 * n + 2]), 6)    # interior c3
        self.assertEqual(len(table[n * n - 1]), 2)    # acute corner e5

    def test_neighbors_symmetric(self):
        table = neighbor_table(6)
        for a, nbs in enumerate(table):
            for b in nbs:
                self.assertIn(a, table[b])

    def test_cell_names_round_trip(self):
        for cell in range(49):
            self.assertEqual(parse_cell(7, cell_name(7, cell)), cell)
        self.assertEqual(parse_cell(7, "c2"), 1 * 7 + 2)
        with self.assertRaises(IllegalMove):
            parse_cell(7, "h1")
        with self.assertRaises(IllegalMove):
            parse_cell(7, "zz")


class LegalityTests(unittest.TestCase):
    def test_alternating_colours(self):
        b = HexBoard(3)
        b.play(0)
        b.play(4)
        self.assertEqual(b.cells[0], RED)
        self.assertEqual(b.cells[4], BLUE)
        self.assertEqual(b.to_move, RED)

    def test_occupied_cell_rejected(self):
        b = HexBoard(3)
        b.play(4)
        with self.assertRaises(IllegalMove):
            b.play(4)
        self.assertEqual(b.to_move, BLUE)  # failed move changes nothing

    def test_off_board_rejected(self):
        b = HexBoard(3)
        for bad in (-1, 9, 100, "a1", None):
            with self.assertRaises(IllegalMove):
                b.play(bad)
        self.assertFalse(b.is_legal(9))

    def test_no_moves_after_win(self):
        b = HexBoard(2)
        b.play(0)   # red a1
        b.play(2)   # blue a2
        b.play(1)   # red b1: connects left-right on row 1
        self.assertEqual(b.winner, RED)
        self.assertEqual(b.legal_moves(), [])
        with self.assertRaises(IllegalMove):
            b.play(3)


class WinDetectionTests(unittest.TestCase):
    def test_red_straight_row(self):
        b = HexBoard.from_rows(["...", "RRR", "B.B"])
        self.assertEqual(b.winner, RED)

    def test_blue_straight_column(self):
        b = HexBoard.from_rows([".B.", "RBR", ".B."])
        self.assertEqual(b.winner, BLUE)

    def test_red_diagonal_chain(self):
        # Moving down-left is a hex adjacency (r+1, c-1).
        b = HexBoard.from_rows(["..RR", ".R..", "R...", "BBB."])
        self.assertEqual(b.winner, RED)

    def test_wrong_diagonal_is_not_connected(self):
        # (r+1, c+1) is NOT adjacent on a hex board.
        b = HexBoard.from_rows(["R...", ".R..", "..R.", "...R"])
        self.assertEqual(b.winner, EMPTY)

    def test_blue_needs_top_and_bottom(self):
        b = HexBoard.from_rows([".B..", ".B..", ".B..", "...."])
        self.assertEqual(b.winner, EMPTY)
        b.to_move = BLUE
        b.play(3 * 4 + 1)
        self.assertEqual(b.winner, BLUE)

    def test_red_edge_stones_do_not_help_blue(self):
        b = HexBoard.from_rows(["R..", "R..", "R.."])
        self.assertEqual(b.winner, EMPTY)

    def test_winning_move_detected_incrementally(self):
        b = HexBoard(4)
        # red builds row 2 while blue plays elsewhere
        for red, blue in ((4, 0), (5, 1), (6, 2)):
            b.play(red)
            self.assertEqual(b.winner, EMPTY)
            b.play(blue)
        self.assertEqual(b.play(7), RED)

    def test_union_find_matches_flood_fill_on_random_full_boards(self):
        rng = random.Random(3)
        for n in (3, 5, 8):
            for _ in range(40):
                b = HexBoard(n)
                order = list(range(n * n))
                rng.shuffle(order)
                cells = [EMPTY] * (n * n)
                color = RED
                for cell in order:
                    cells[cell] = color
                    color = BLUE if color == RED else RED
                # Play the same fill incrementally; the first win must match.
                for cell in order:
                    b.to_move = cells[cell]
                    b.play(cell)
                    if b.winner:
                        break
                self.assertEqual(b.winner, full_board_winner(n, cells))

    def test_copy_is_independent(self):
        b = HexBoard(3)
        b.play(0)
        c = b.copy()
        c.play(1)
        self.assertEqual(b.cells[1], EMPTY)
        self.assertEqual(len(b.moves), 1)
        self.assertEqual(len(c.moves), 2)


if __name__ == "__main__":
    unittest.main()
