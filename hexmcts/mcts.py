"""Monte-Carlo tree search (UCT) for Hex.

Each iteration runs the four classic phases:

1. **Selection** - descend from the root, picking the child that maximises
   the UCB1 score ``w/n + c * sqrt(ln N / n)`` until reaching a node with
   untried moves.
2. **Expansion** - add one child for a random untried move.
3. **Simulation** - finish the game with a uniformly random playout.
4. **Backpropagation** - credit the winner along the path.

Hex has a property that makes playouts cheap: the game can never end in a
draw, and playing on after one side has connected never changes who won.
So a random playout is equivalent to randomly assigning the remaining
empty cells (alternating colours) and asking which side owns a winning
chain on the *full* board - one random sample plus one flood fill, no per-move
win checks.  The same property lets the tree ignore terminal states: the
winner of the fully filled board is the winner of the game.
"""

import math
import random
import time

from .board import (EMPTY, RED, BLUE, SWAP, bridge_table, full_board_winner,
                    neighbor_table, other, transpose)


def opponent_wins(board):
    """Cells where the side *not* to move would win by playing next."""
    out = []
    for move in board.legal_moves():
        if move == SWAP:
            continue
        trial = board.copy()
        trial.to_move = other(board.to_move)
        if trial.play(move):
            out.append(move)
    return out


class Node(object):
    __slots__ = ("move", "parent", "player", "children", "untried", "wins", "visits",
                 "amaf_wins", "amaf_visits")

    def __init__(self, move, parent, player, untried):
        self.move = move          # cell played to reach this node (None at root)
        self.parent = parent
        self.player = player      # colour that played ``move``
        self.children = []
        self.untried = untried    # moves not yet expanded (drawn at random)
        self.wins = 0.0
        self.visits = 0
        # All-moves-as-first statistics (RAVE): playouts from the parent in
        # which ``player`` ended up owning ``move`` at any point.
        self.amaf_wins = 0.0
        self.amaf_visits = 0

    def win_rate(self):
        return self.wins / self.visits if self.visits else 0.0


class SearchResult(object):
    """Outcome of one search: chosen move plus per-move statistics."""

    def __init__(self, move, iterations, elapsed, children, reason=None):
        self.move = move
        self.reused = 0          # visits inherited from the previous search
        # Set when the move was found without playouts: "winning move" or
        # "forced block".
        self.reason = reason
        self.iterations = iterations
        self.elapsed = elapsed
        # list of (move, visits, win_rate) sorted by visits, descending
        self.children = children

    @property
    def win_rate(self):
        for move, visits, rate in self.children:
            if move == self.move:
                return rate
        return 0.0

    def __repr__(self):
        return "SearchResult(move=%r, iterations=%d, win_rate=%.3f)" % (
            self.move, self.iterations, self.win_rate)


class MCTS(object):
    """UCT searcher.

    Parameters
    ----------
    iterations:
        Number of playouts (tree iterations) per move.
    c:
        Exploration constant in the UCB1 formula.
    seed:
        Seed for the private ``random.Random`` instance (``None`` = random).
    time_limit:
        Optional wall-clock cap in seconds; the search stops early if hit.
    """

    def __init__(self, iterations=1000, c=1.0, seed=None, time_limit=None,
                 reuse=False, rave=0, bridges=False):
        if iterations < 1:
            raise ValueError("iterations must be >= 1")
        if not c >= 0:   # also rejects NaN
            raise ValueError("exploration constant c must be >= 0, got %r" % (c,))
        if time_limit is not None and not time_limit > 0:
            raise ValueError("time_limit must be positive, got %r" % (time_limit,))
        self.iterations = iterations
        self.c = c
        self.rng = random.Random(seed)
        self.time_limit = time_limit
        # Tree reuse: keep the searched tree and, on the next call, start
        # from the subtree for the moves played since (if it was expanded).
        self.reuse = reuse
        # RAVE equivalence constant k: 0 disables RAVE; otherwise a child's
        # value blends its AMAF rate with weight sqrt(k / (3 n + k)).
        if rave < 0:
            raise ValueError("rave must be >= 0, got %r" % (rave,))
        self.rave = rave
        # Bridge-aware playouts: when a playout move intrudes into a bridge
        # between two of the opponent's stones, the opponent answers in the
        # other carrier cell instead of playing at random.
        self.bridges = bridges
        self._tree = None        # (root node, board.moves at that root)

    def search(self, board):
        """Return a :class:`SearchResult` for the side to move on ``board``."""
        if board.winner:
            raise ValueError("cannot search a finished game")
        legal = board.legal_moves()
        if not legal:
            raise ValueError("no legal moves")
        rng = self.rng
        n = board.n
        size = n * n
        neighbors = neighbor_table(n)
        c = self.c
        root_cells = board.cells
        root_player = other(board.to_move)  # the side that "moved into" root

        # A move that wins on the spot needs no search.
        for move in legal:
            trial = board.copy()
            if trial.play(move):
                return SearchResult(move, 0, 0.0, [(move, 0, 1.0)], "winning move")

        # If the opponent threatens to win on the spot, only a stone on a
        # threatened cell can save the game: search just those cells (and
        # play the block outright when there is a single one).
        threats = opponent_wins(board)
        if len(threats) == 1:
            return SearchResult(threats[0], 0, 0.0, [(threats[0], 0, 0.0)],
                                "forced block")
        candidates = threats or legal

        root = self._reused_root(board) if (self.reuse and not threats) else None
        reused = root.visits if root is not None else 0
        if root is None:
            root = Node(None, None, root_player, list(candidates))
        # Swap rule: at the root (Blue's first move) the stone to take over
        # is fixed; from an empty board it is whatever Red plays at depth 1,
        # and Blue's replies there include SWAP.
        opening = board.swap and not board.moves
        fixed_first = board.moves[0] if board.can_swap() else None

        def apply_swap(cells, first):
            cells[first] = EMPTY
            cells[transpose(n, first)] = BLUE
        rave_k = self.rave
        bridges = bridge_table(n) if self.bridges else None
        randbelow = rng.randrange
        sample = rng.sample

        start = time.time()
        done = 0
        for done in range(1, self.iterations + 1):
            node = root
            cells = list(root_cells)
            to_move = board.to_move

            # 1. selection
            while not node.untried and node.children:
                log_n = math.log(node.visits)
                best, best_score = None, -math.inf
                for child in node.children:
                    q = child.wins / child.visits
                    if rave_k and child.amaf_visits:
                        beta = math.sqrt(rave_k / (3.0 * child.visits + rave_k))
                        q = (1 - beta) * q + beta * child.amaf_wins / child.amaf_visits
                    score = q + c * math.sqrt(log_n / child.visits)
                    if score > best_score:
                        best, best_score = child, score
                node = best
                if node.move == SWAP:
                    apply_swap(cells, fixed_first if fixed_first is not None
                               else node.parent.move)
                else:
                    cells[node.move] = to_move
                to_move = BLUE if to_move == RED else RED

            # 2. expansion
            if node.untried:
                # Untried lists are kept unshuffled; draw a random entry by
                # swapping it to the end (cheaper than shuffling every list).
                untried = node.untried
                j = randbelow(len(untried))
                untried[j], untried[-1] = untried[-1], untried[j]
                move = untried.pop()
                if move == SWAP:
                    apply_swap(cells, fixed_first if fixed_first is not None
                               else node.move)
                else:
                    cells[move] = to_move
                empties = [i for i in range(size) if cells[i] == EMPTY]
                child_untried = list(empties)
                if opening and node is root:
                    child_untried.append(SWAP)
                child = Node(move, node, to_move, child_untried)
                node.children.append(child)
                node = child
                to_move = BLUE if to_move == RED else RED

            else:
                empties = [i for i in range(size) if cells[i] == EMPTY]

            # 3. simulation: a random playout only decides which empty cells
            # each side gets, so sample the side to move's share (it moves
            # first, so it gets the extra cell on an odd count) and give
            # the rest to the opponent.
            if bridges is not None:
                rng.shuffle(empties)
                color, reply, i, m = to_move, None, 0, len(empties)
                while True:
                    if reply is not None:
                        cell, reply = reply, None
                    else:
                        while i < m and cells[empties[i]] != EMPTY:
                            i += 1
                        if i == m:
                            break
                        cell = empties[i]
                    cells[cell] = color
                    color = BLUE if color == RED else RED
                    # Did that stone cut into one of ``color``'s bridges?
                    for alt, a, b in bridges[cell]:
                        if (cells[alt] == EMPTY and cells[a] == color
                                and cells[b] == color):
                            reply = alt
                            break
            else:
                other_color = BLUE if to_move == RED else RED
                for cell in empties:
                    cells[cell] = other_color
                for cell in sample(empties, (len(empties) + 1) // 2):
                    cells[cell] = to_move
            winner = full_board_winner(n, cells, neighbors)

            # 4. backpropagation
            leaf = node
            while node is not None:
                node.visits += 1
                if node.player == winner:
                    node.wins += 1.0
                node = node.parent
            if rave_k:
                # Every child whose cell its player ended up owning shares
                # this playout's result (cells only fill, so it was empty
                # at the parent).
                node = leaf
                while node is not None:
                    for ch in node.children:
                        if ch.move >= 0 and cells[ch.move] == ch.player:
                            ch.amaf_visits += 1
                            if ch.player == winner:
                                ch.amaf_wins += 1.0
                    node = node.parent

            if self.time_limit is not None and time.time() - start > self.time_limit:
                break

        elapsed = time.time() - start
        stats = sorted(((ch.move, ch.visits, ch.win_rate()) for ch in root.children),
                       key=lambda t: (-t[1], t[0]))
        best_move = stats[0][0]
        if self.reuse:
            self._tree = (root, list(board.moves))
        result = SearchResult(best_move, done, elapsed, stats)
        result.reused = reused
        return result

    def _reused_root(self, board):
        """The stored subtree for ``board`` (detached from its parent), or
        None when the moves since the last search were never expanded."""
        if self._tree is None:
            return None
        node, moves = self._tree
        if board.moves[:len(moves)] != moves:
            return None
        for move in board.moves[len(moves):]:
            node = next((ch for ch in node.children if ch.move == move), None)
            if node is None:
                return None
        if not node.children and not node.untried:
            return None
        node.parent = None
        return node

    def choose(self, board):
        return self.search(board).move
