"""Bridge patterns and bridge-saving playouts."""

import unittest

from hexmcts.board import BLUE, HexBoard, bridge_table, neighbor_table
from hexmcts.game import parse_agent
from hexmcts.mcts import MCTS


class BridgeTableTests(unittest.TestCase):
    def test_known_bridge(self):
        # a1 and b2 share neighbours b1 and a2: intruding at b1 leaves a2.
        table = bridge_table(3)
        self.assertIn((3, 0, 4), table[1])
        self.assertIn((1, 0, 4), table[3])

    def test_every_entry_is_a_real_bridge(self):
        n = 5
        nbrs = [set(t) for t in neighbor_table(n)]
        for x, entries in enumerate(bridge_table(n)):
            for other, a, b in entries:
                self.assertNotIn(b, nbrs[a])
                self.assertEqual(nbrs[a] & nbrs[b], {x, other})

    def test_interior_cell_has_six_bridge_partners(self):
        n = 7
        centre = 3 * n + 3
        partners = {b if a == centre else a
                    for entries in bridge_table(n) for _, a, b in entries
                    if centre in (a, b)}
        self.assertEqual(len(partners), 6)


class BridgePlayoutTests(unittest.TestCase):
    def test_search_is_legal_and_deterministic(self):
        b = HexBoard(5)
        b.play(12)
        r1 = MCTS(iterations=400, seed=3, bridges=True).search(b)
        r2 = MCTS(iterations=400, seed=3, bridges=True).search(b)
        self.assertIn(r1.move, b.legal_moves())
        self.assertEqual(r1.children, r2.children)

    def test_bridge_playouts_value_a_bridge_connection(self):
        # Red's a2 and b3 form a bridge (carrier b2/a3) and b3-d2 another
        # (carrier c2/c3).  With bridge replies in playouts Blue's best
        # move should look worse than under uniform playouts.
        b = HexBoard.from_rows(["....", "R..R", ".R..", "...."], to_move=BLUE)
        plain = MCTS(iterations=3000, seed=1).search(b)
        bridged = MCTS(iterations=3000, seed=1, bridges=True).search(b)
        best_blue_plain = max(rate for _, _, rate in plain.children)
        best_blue_bridged = max(rate for _, _, rate in bridged.children)
        self.assertLess(best_blue_bridged, best_blue_plain)

    def test_agent_spec(self):
        self.assertTrue(parse_agent("mcts:100:rave:bridge").engine.bridges)
        self.assertFalse(parse_agent("mcts:100").engine.bridges)


if __name__ == "__main__":
    unittest.main()
