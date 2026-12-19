"""MCTS behaviour: legality, tactics, determinism and strength."""

import time
import unittest

from hexmcts.board import HexBoard, RED, BLUE
from hexmcts.game import round_robin, parse_agent, play_game, RandomPlayer, MCTSPlayer
from hexmcts.mcts import MCTS


class MCTSTests(unittest.TestCase):
    def test_returns_legal_move(self):
        b = HexBoard(5)
        b.play(12)
        r = MCTS(iterations=200, seed=1).search(b)
        self.assertIn(r.move, b.legal_moves())
        self.assertEqual(r.iterations, 200)
        self.assertEqual(sum(v for _, v, _ in r.children), 200)

    def test_takes_immediate_win(self):
        b = HexBoard.from_rows(["....", "RRR.", "BB..", "B..."], to_move=RED)
        r = MCTS(iterations=50, seed=0).search(b)
        self.assertIn(r.move, (3, 7))  # d1 and d2 both complete the chain
        self.assertEqual(b.copy().play(r.move), RED)
        self.assertEqual(r.iterations, 0)  # found before any playout

    def test_blocks_immediate_loss(self):
        # Blue threatens to finish the b-column at b4; red must block.
        b = HexBoard.from_rows([".B..", ".B.R", ".B..", "R..."], to_move=RED)
        r = MCTS(iterations=3000, seed=2).search(b)
        self.assertEqual(r.move, 3 * 4 + 1)

    def test_blocks_single_threat_without_playouts(self):
        b = HexBoard.from_rows([".B..", ".B.R", ".B..", "R..."], to_move=RED)
        for seed in range(5):
            r = MCTS(iterations=20, seed=seed).search(b)
            self.assertEqual(r.move, 3 * 4 + 1)
            self.assertEqual(r.iterations, 0)
            self.assertEqual(r.reason, "forced block")
        player = MCTSPlayer(20, seed=0)
        self.assertEqual(player.describe(b, player.choose(b)), "forced block")

    def test_double_threat_limits_search_to_threat_cells(self):
        # Blue's chain b1-b2-b3 can finish at a4 or b4 (both touch b3);
        # the search only considers those two cells.
        from hexmcts.mcts import opponent_wins
        b = HexBoard.from_rows([".B..", ".B.R", ".B..", "...R"], to_move=RED)
        self.assertEqual(sorted(opponent_wins(b)), [12, 13])
        r = MCTS(iterations=50, seed=1).search(b)
        self.assertIn(r.move, (12, 13))
        self.assertEqual(sorted(m for m, _, _ in r.children), [12, 13])

    def test_seeded_search_is_deterministic(self):
        b = HexBoard(5)
        a = MCTS(iterations=500, seed=9).search(b)
        c = MCTS(iterations=500, seed=9).search(b)
        self.assertEqual(a.move, c.move)
        self.assertEqual(a.children, c.children)

    def test_rejects_finished_game(self):
        b = HexBoard.from_rows(["RR", ".."])
        with self.assertRaises(ValueError):
            MCTS(iterations=10).search(b)

    def test_rejects_bad_parameters(self):
        for kwargs in ({"c": -1.0}, {"c": float("nan")}, {"time_limit": 0},
                       {"iterations": 0}):
            with self.assertRaises(ValueError, msg=str(kwargs)):
                MCTS(**kwargs)

    def test_zero_exploration_still_searches(self):
        # c=0 is pure exploitation; selection must still pick a child.
        b = HexBoard(4)
        r = MCTS(iterations=300, c=0.0, seed=3).search(b)
        self.assertIn(r.move, range(16))
        self.assertEqual(r.iterations, 300)

    def test_seeded_games_are_reproducible(self):
        g1 = play_game(MCTSPlayer(300, seed=4), RandomPlayer(5), 5)
        g2 = play_game(MCTSPlayer(300, seed=4), RandomPlayer(5), 5)
        self.assertEqual(g1.moves, g2.moves)
        self.assertEqual(g1.winner, g2.winner)


class TreeReuseTests(unittest.TestCase):
    def test_subtree_carries_over(self):
        b = HexBoard(5)
        engine = MCTS(iterations=3000, seed=1, reuse=True)
        first = engine.search(b)
        self.assertEqual(first.reused, 0)
        b.play(first.move)
        b.play(MCTS(iterations=3000, seed=1).search(b).move)   # opponent reply
        second = engine.search(b)
        self.assertGreater(second.reused, 0)
        self.assertEqual(second.iterations, 3000)
        # The reused root's own first visit (its expansion) has no child.
        self.assertEqual(sum(v for _, v, _ in second.children),
                         second.reused + 3000 - 1)

    def test_unrelated_position_starts_fresh(self):
        engine = MCTS(iterations=500, seed=1, reuse=True)
        engine.search(HexBoard(5))
        fresh = HexBoard.from_moves(5, [24, 23])
        engine._tree = (engine._tree[0], [3])      # history does not match
        self.assertEqual(engine.search(fresh).reused, 0)

    def test_reuse_off_by_default(self):
        engine = MCTS(iterations=200, seed=1)
        engine.search(HexBoard(4))
        self.assertIsNone(engine._tree)

    def test_agent_spec(self):
        p = parse_agent("mcts:300:c=0.5:reuse")
        self.assertTrue(p.engine.reuse)
        self.assertAlmostEqual(p.engine.c, 0.5)
        self.assertFalse(parse_agent("mcts:300").engine.reuse)


class RaveTests(unittest.TestCase):
    def test_amaf_statistics_are_collected(self):
        engine = MCTS(iterations=600, seed=1, rave=300)
        b = HexBoard(4)
        engine_plain = MCTS(iterations=600, seed=1)
        # AMAF counts at the root exceed real visits: each playout updates
        # every child whose cell red ended up owning.
        engine.reuse = True
        r = engine.search(b)
        root = engine._tree[0]
        self.assertGreater(sum(ch.amaf_visits for ch in root.children),
                           sum(ch.visits for ch in root.children))
        engine_plain.reuse = True
        engine_plain.search(b)
        self.assertEqual(sum(ch.amaf_visits for ch in engine_plain._tree[0].children), 0)

    def test_timed_agent_specs(self):
        import time
        p = parse_agent("mcts::t=0.2:rave")
        self.assertEqual(p.engine.time_limit, 0.2)
        self.assertEqual(p.engine.rave, 300)
        start = time.time()
        r = p.engine.search(HexBoard(7))
        self.assertLess(time.time() - start, 1.0)
        self.assertGreater(r.iterations, 10)
        capped = parse_agent("mcts:50:t=5")
        self.assertEqual(capped.engine.search(HexBoard(5)).iterations, 50)
        for bad in ("mcts::t=x", "mcts::t=0", "mcts::t=-1"):
            with self.assertRaises(ValueError):
                parse_agent(bad)

    def test_rave_specs_and_validation(self):
        self.assertEqual(parse_agent("mcts:100:rave").engine.rave, 300)
        self.assertEqual(parse_agent("mcts:100:rave=50:c=0.5").engine.rave, 50)
        for bad in ("mcts:100:rave=x", "mcts:100:rave=-1"):
            with self.assertRaises(ValueError):
                parse_agent(bad)

    def test_rave_beats_plain_uct_on_5x5(self):
        standings, _, _ = round_robin(["mcts:500:rave", "mcts:500"], size=5,
                                      games_per_pair=10, seed=4)
        self.assertGreaterEqual(standings["mcts:500:rave"].wins, 6)


class StrengthTests(unittest.TestCase):
    def test_mcts_2000_beats_random_on_5x5(self):
        """Seeded: MCTS(2000 playouts) wins >= 75% of 20 games vs random."""
        start = time.time()
        standings, pairs, records = round_robin(
            ["mcts:2000", "random"], size=5, games_per_pair=20, seed=11)
        elapsed = time.time() - start
        self.assertEqual(len(records), 20)
        self.assertEqual(sum(1 for r in records if r.red_name == "mcts:2000"), 10)
        self.assertGreaterEqual(standings["mcts:2000"].win_rate, 0.75)
        self.assertLess(elapsed, 60.0)


class AgentSpecTests(unittest.TestCase):
    def test_parse_specs(self):
        self.assertIsInstance(parse_agent("random"), RandomPlayer)
        p = parse_agent("mcts:150:c=0.5")
        self.assertEqual(p.engine.iterations, 150)
        self.assertAlmostEqual(p.engine.c, 0.5)
        for bad in ("alphazero", "mcts:10:k=2", "random:3"):
            with self.assertRaises(ValueError):
                parse_agent(bad)


if __name__ == "__main__":
    unittest.main()
