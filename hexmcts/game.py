"""Players, single games, transcripts and round-robin tournaments."""

import math
import random
import time

from .board import HexBoard, RED, BLUE, COLOR_NAMES, cell_name
from .mcts import MCTS


class RandomPlayer(object):
    """Plays a uniformly random legal move."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.name = "random"

    def choose(self, board):
        return self.rng.choice(board.legal_moves())

    def describe(self, board, move):
        return ""


class MCTSPlayer(object):
    """Wraps :class:`hexmcts.mcts.MCTS` as a player."""

    def __init__(self, iterations=1000, c=1.0, seed=None, name=None, reuse=False,
                 rave=0, time_limit=None, bridges=False):
        self.engine = MCTS(iterations=iterations, c=c, seed=seed, reuse=reuse,
                           rave=rave, time_limit=time_limit, bridges=bridges)
        self.name = name or ("mcts:%d" % iterations if c == 1.0
                             else "mcts:%d:c=%g" % (iterations, c))
        self._last = None

    def choose(self, board):
        self._last = self.engine.search(board)
        return self._last.move

    def describe(self, board, move):
        r = self._last
        if r is None:
            return ""
        if r.reason:
            return r.reason
        return "%d playouts, est. win %.0f%%" % (r.iterations, 100 * r.win_rate)


def parse_agent(spec, seed=None):
    """Build a player from a spec string.

    ``random``, ``mcts:2000``, ``mcts:2000:c=0.5`` (exploration constant)
    or ``mcts:2000:reuse`` (keep the search tree between moves) or
    ``mcts:2000:rave`` / ``mcts:2000:rave=K`` (RAVE, default K=300) or
    ``mcts:2000:bridge`` (bridge-saving playouts); options
    can be combined, e.g. ``mcts:2000:c=0.5:reuse``.  ``t=SECONDS`` adds a
    per-move time limit; with no playout count (``mcts::t=0.5``) the clock
    alone decides.  Timed games are not reproducible from the seed.
    """
    parts = spec.strip().lower().split(":")
    kind = parts[0]
    if kind == "random" and len(parts) == 1:
        return RandomPlayer(seed)
    if kind == "mcts":
        try:
            iterations = int(parts[1]) if len(parts) > 1 and parts[1] else None
        except ValueError:
            raise ValueError("playout count must be an integer in %r" % spec)
        time_limit = None
        c = 1.0
        reuse = False
        rave = 0
        bridges = False
        for extra in parts[2:]:
            if extra == "bridge":
                bridges = True
                continue
            if extra == "reuse":
                reuse = True
                continue
            if extra == "rave":
                rave = 300
                continue
            key, _, value = extra.partition("=")
            if key == "t" and value:
                try:
                    time_limit = float(value)
                except ValueError:
                    raise ValueError("t must be a number of seconds in %r" % spec)
                continue
            if key == "rave" and value:
                try:
                    rave = int(value)
                except ValueError:
                    raise ValueError("rave must be an integer in %r" % spec)
                continue
            if key != "c" or not value:
                raise ValueError("unknown MCTS option %r in %r" % (extra, spec))
            try:
                c = float(value)
            except ValueError:
                raise ValueError("c must be a number in %r" % spec)
        if iterations is None:
            iterations = 10 ** 9 if time_limit is not None else 1000
        player = MCTSPlayer(iterations, c, seed, reuse=reuse, rave=rave,
                            time_limit=time_limit, bridges=bridges)
        player.name = spec.strip()
        return player
    raise ValueError("unknown agent spec %r (use random, mcts:N, mcts:N:c=X "
                     "or mcts:N:reuse)" % spec)


class GameRecord(object):
    """Everything needed to replay and report one game."""

    def __init__(self, size, red_name, blue_name, moves, notes, winner, seconds,
                 swap=False):
        self.size = size
        self.swap = swap
        self.red_name = red_name
        self.blue_name = blue_name
        self.moves = moves
        self.notes = notes
        self.winner = winner
        self.seconds = seconds

    @property
    def winner_name(self):
        return self.red_name if self.winner == RED else self.blue_name

    def final_board(self):
        return HexBoard.from_moves(self.size, self.moves, swap=self.swap)

    def transcript(self):
        """Plain-text transcript: header, numbered moves and final board."""
        lines = ["%dx%d Hex%s: %s (red, left-right) vs %s (blue, top-bottom)"
                 % (self.size, self.size, " (swap rule)" if self.swap else "",
                    self.red_name, self.blue_name)]
        for i, (move, note) in enumerate(zip(self.moves, self.notes)):
            color = "red " if i % 2 == 0 else "blue"
            line = "%3d. %s %-4s" % (i + 1, color, cell_name(self.size, move))
            if note:
                line += "  (%s)" % note
            lines.append(line.rstrip())
        lines.append(self.final_board().ascii())
        lines.append("winner: %s (%s) after %d moves, %.2fs"
                     % (COLOR_NAMES[self.winner], self.winner_name,
                        len(self.moves), self.seconds))
        return "\n".join(lines)


def play_game(red, blue, size=7, on_move=None, swap=False):
    """Play ``red`` against ``blue`` to completion; return a GameRecord.
    ``swap`` enables the pie rule (Blue may take over Red's first stone)."""
    board = HexBoard(size, swap=swap)
    notes = []
    start = time.time()
    while not board.winner:
        player = red if board.to_move == RED else blue
        move = player.choose(board)
        notes.append(player.describe(board, move))
        board.play(move)
        if on_move is not None:
            on_move(board, move)
    return GameRecord(size, red.name, blue.name, list(board.moves), notes,
                      board.winner, time.time() - start, swap)


def game_seed(base_seed, pair_index, game_index, slot):
    """Deterministic per-game, per-player seed."""
    return ((base_seed * 1000003 + pair_index) * 10007 + game_index) * 2 + slot


class Standing(object):
    def __init__(self, name):
        self.name = name
        self.wins = 0
        self.games = 0
        self.red_wins = 0
        self.red_games = 0

    @property
    def win_rate(self):
        return self.wins / self.games if self.games else 0.0


def _play_scheduled(task):
    """Play one scheduled tournament game (module level so worker
    processes can run it)."""
    a, b, a_seed, b_seed, a_is_red, size, swap = task
    pa, pb = parse_agent(a, a_seed), parse_agent(b, b_seed)
    red, blue = (pa, pb) if a_is_red else (pb, pa)
    return play_game(red, blue, size, swap=swap)


def round_robin(agent_specs, size=5, games_per_pair=10, seed=0, on_game=None,
                swap=False, jobs=1):
    """Every pair of agents plays ``games_per_pair`` games, colours alternating.

    Returns ``(standings, pair_results, records)`` where ``standings`` maps
    agent name -> :class:`Standing`, ``pair_results`` maps
    ``(a, b) -> wins of a against b`` and ``records`` lists every GameRecord.
    With ``jobs > 1`` games run in that many worker processes; every game
    keeps its own seed, so results are identical to a serial run.
    """
    names = [s.strip() for s in agent_specs]
    if len(set(names)) != len(names):
        raise ValueError("agent specs must be unique")
    if jobs < 1:
        raise ValueError("jobs must be >= 1")
    standings = {name: Standing(name) for name in names}
    pair_results = {}
    tasks = []
    pair_index = 0
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            pair_results[(a, b)] = 0
            pair_results[(b, a)] = 0
            for g in range(games_per_pair):
                tasks.append((a, b, game_seed(seed, pair_index, g, 0),
                              game_seed(seed, pair_index, g, 1), g % 2 == 0, size, swap))
            pair_index += 1

    records = []
    pool = None
    if jobs > 1 and len(tasks) > 1:
        import multiprocessing
        pool = multiprocessing.Pool(min(jobs, len(tasks)))
        results = pool.imap(_play_scheduled, tasks)
    else:
        results = (_play_scheduled(t) for t in tasks)
    try:
        for rec in results:
            records.append(rec)
            winner = rec.winner_name
            loser = rec.blue_name if winner == rec.red_name else rec.red_name
            pair_results[(winner, loser)] += 1
            for name, color in ((rec.red_name, RED), (rec.blue_name, BLUE)):
                st = standings[name]
                st.games += 1
                if color == RED:
                    st.red_games += 1
                if rec.winner == color:
                    st.wins += 1
                    if color == RED:
                        st.red_wins += 1
            if on_game is not None:
                on_game(rec)
    finally:
        if pool is not None:
            pool.close()
            pool.join()
    return standings, pair_results, records


def format_table(names, standings, pair_results):
    """Cross table: row agent's wins against column agent, plus totals."""
    width = max(10, max(len(n) for n in names) + 2)
    header = "".ljust(width) + "".join(n.rjust(width) for n in names) + "   total   win%"
    lines = [header]
    for a in names:
        row = a.ljust(width)
        for b in names:
            cell = "-" if a == b else str(pair_results.get((a, b), 0))
            row += cell.rjust(width)
        st = standings[a]
        row += "  %3d/%-3d %5.1f%%" % (st.wins, st.games, 100 * st.win_rate)
        lines.append(row)
    return "\n".join(lines)


def elo_from_score(score):
    """Elo difference implied by an expected score; +/-inf at 0 and 1."""
    if score <= 0.0:
        return -math.inf
    if score >= 1.0:
        return math.inf
    return -400.0 * math.log10(1.0 / score - 1.0)


def elo_interval(wins, games, z=1.96):
    """(elo, low, high): Elo difference for ``wins`` out of ``games`` with a
    95% Wilson score interval mapped to Elo.  Hex has no draws, so each
    game is a Bernoulli trial."""
    if games <= 0:
        raise ValueError("need at least one game")
    p = wins / float(games)
    denom = 1.0 + z * z / games
    centre = (p + z * z / (2 * games)) / denom
    half = z * math.sqrt(p * (1 - p) / games + z * z / (4.0 * games * games)) / denom
    return (elo_from_score(p), elo_from_score(max(0.0, centre - half)),
            elo_from_score(min(1.0, centre + half)))


def _fmt_elo(x):
    if math.isinf(x):
        return "+inf" if x > 0 else "-inf"
    return "%+.0f" % (round(x) + 0.0)   # + 0.0 turns -0 into +0


def format_elo(names, pair_results):
    """One line per pair: score and Elo difference with its 95% interval,
    from the first-named agent's point of view."""
    lines = []
    width = max(len(n) for n in names)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            w, l = pair_results.get((a, b), 0), pair_results.get((b, a), 0)
            if w + l == 0:
                continue
            elo, low, high = elo_interval(w, w + l)
            lines.append("%s vs %s  %2d-%-2d  Elo %5s  (95%% CI %s .. %s)" % (
                a.ljust(width), b.ljust(width), w, l, _fmt_elo(elo),
                _fmt_elo(low), _fmt_elo(high)))
    return "\n".join(lines)


def budget_ladder(budgets, size=7, games=10, seed=0, suffix="", on_game=None,
                  jobs=1):
    """Play each budget against the next smaller one.

    ``budgets`` are playout counts; ``suffix`` is appended to every agent
    spec (e.g. ``":rave"``).  Returns a list of ``(high, low, high_wins,
    games)`` rungs; the curve is monotone when every higher budget wins at
    least half its games."""
    budgets = sorted(set(budgets))
    if len(budgets) < 2:
        raise ValueError("a ladder needs at least two different budgets")
    rungs = []
    for i, (low, high) in enumerate(zip(budgets, budgets[1:])):
        hi_spec, lo_spec = "mcts:%d%s" % (high, suffix), "mcts:%d%s" % (low, suffix)
        _, pairs, _ = round_robin([hi_spec, lo_spec], size, games, seed + i, on_game,
                                  jobs=jobs)
        rungs.append((hi_spec, lo_spec, pairs[(hi_spec, lo_spec)], games))
    return rungs


def bradley_terry(names, pair_results, prior=0.5, iterations=1000):
    """Elo ratings fitted to all head-to-head results at once.

    Bradley-Terry maximum likelihood via the MM algorithm, with ``prior``
    virtual wins added in both directions for every pair that played, so
    clean sweeps give finite ratings.  Ratings are shifted to average 0.
    Returns ``{name: elo}``."""
    wins = {a: 0.0 for a in names}
    games = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            w_ab = pair_results.get((a, b), 0)
            w_ba = pair_results.get((b, a), 0)
            if w_ab + w_ba == 0:
                continue
            games[(a, b)] = games[(b, a)] = w_ab + w_ba + 2 * prior
            wins[a] += w_ab + prior
            wins[b] += w_ba + prior
    gamma = {a: 1.0 for a in names}
    for _ in range(iterations):
        new = {}
        for a in names:
            denom = sum(n / (gamma[a] + gamma[b])
                        for (x, b), n in games.items() if x == a)
            new[a] = wins[a] / denom if denom else gamma[a]
        # Normalise the geometric mean to 1 to keep numbers stable.
        log_mean = sum(math.log(g) for g in new.values()) / len(new)
        gamma = {a: g / math.exp(log_mean) for a, g in new.items()}
    return {a: 400.0 * math.log10(g) for a, g in gamma.items()}


def format_ratings(names, pair_results):
    ratings = bradley_terry(names, pair_results)
    width = max(len(n) for n in names)
    order = sorted(names, key=lambda n: -ratings[n])
    return "\n".join("%2d. %s  %s" % (i + 1, n.ljust(width), _fmt_elo(ratings[n]))
                     for i, n in enumerate(order))


def format_lengths(names, records):
    """Average game length overall and in each agent's wins: a quick
    measure of how decisively an agent converts."""
    lengths = [len(r.moves) for r in records]
    lines = ["game length: average %.1f moves (shortest %d, longest %d)"
             % (sum(lengths) / float(len(lengths)), min(lengths), max(lengths))]
    width = max(len(n) for n in names)
    for name in names:
        won = [len(r.moves) for r in records if r.winner_name == name]
        if won:
            lines.append("  %s wins in %.1f moves on average" % (
                name.ljust(width), sum(won) / float(len(won))))
        else:
            lines.append("  %s won no games" % name.ljust(width))
    return "\n".join(lines)
