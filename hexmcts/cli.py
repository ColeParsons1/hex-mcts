"""Command-line interface for hex-mcts.

Subcommands::

    python3 -m hexmcts tournament --size 5 --agents random mcts:200 mcts:2000 \\
        --games 10 --seed 7 --transcript transcript.txt
    python3 -m hexmcts selfplay --size 7 --red mcts:3000 --blue mcts:300 --seed 1
    python3 -m hexmcts play --size 7 --playouts 3000 --color red
    python3 -m hexmcts analyze --size 7 --moves "d4 c5" --playouts 5000
"""

import argparse
import sys

from .board import (HexBoard, IllegalMove, RED, BLUE, SWAP, COLOR_NAMES, cell_name,
                    parse_cell)
from .game import (parse_agent, play_game, round_robin, format_table, format_elo,
                   budget_ladder, elo_interval, _fmt_elo, format_ratings,
                   format_lengths)
from .mcts import MCTS


def _int_range(lo, hi=None, what="value"):
    """argparse type for an integer in [lo, hi]."""
    def parse(text):
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError("%s must be an integer: %r" % (what, text))
        if value < lo or (hi is not None and value > hi):
            if hi is None:
                raise argparse.ArgumentTypeError("%s must be >= %d" % (what, lo))
            raise argparse.ArgumentTypeError("%s must be in %d..%d" % (what, lo, hi))
        return value
    return parse


def _agent_arg(text):
    try:
        parse_agent(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))
    return text.strip()


def cmd_tournament(args, out):
    names = [a.strip() for a in args.agents]
    if len(names) < 2:
        raise ValueError("a tournament needs at least two agents")
    if len(set(names)) != len(names):
        raise ValueError("agent specs must be unique")
    out.write("Round robin on %dx%d, %d games per pair, seed %d%s\n"
              % (args.size, args.size, args.games, args.seed,
                 ", swap rule" if args.swap else ""))
    out.write("agents: %s\n\n" % ", ".join(names))
    counter = [0]
    w = max(len(n) for n in names)

    def on_game(rec):
        counter[0] += 1
        if not args.quiet:
            out.write("game %3d: %s (red) vs %s (blue) -> %s wins in %d moves\n"
                      % (counter[0], rec.red_name.ljust(w), rec.blue_name.ljust(w),
                         rec.winner_name, len(rec.moves)))
            out.flush()

    standings, pairs, records = round_robin(names, args.size, args.games,
                                            args.seed, on_game, args.swap, args.jobs)
    out.write("\nWins (row agent vs column agent):\n")
    out.write(format_table(names, standings, pairs) + "\n")
    out.write("\nHead-to-head Elo difference (first agent minus second):\n")
    out.write(format_elo(names, pairs) + "\n")
    out.write("\nRatings (Bradley-Terry fit to all games, average 0):\n")
    out.write(format_ratings(names, pairs) + "\n")
    out.write("\n" + format_lengths(names, records) + "\n")
    red_wins = sum(1 for r in records if r.winner == RED)
    out.write("\nfirst-player (red) wins: %d/%d (%.1f%%)\n"
              % (red_wins, len(records), 100.0 * red_wins / max(1, len(records))))
    if args.transcript:
        with open(args.transcript, "w") as f:
            f.write("hex-mcts tournament transcript\n")
            f.write("size %dx%d, %d games per pair, seed %d\n\n"
                    % (args.size, args.size, args.games, args.seed))
            f.write(format_table(names, standings, pairs) + "\n\n")
            for i, rec in enumerate(records):
                f.write("=== game %d ===\n" % (i + 1))
                f.write(rec.transcript() + "\n\n")
        out.write("transcript written to %s (%d games)\n" % (args.transcript, len(records)))
    if args.sgf_dir:
        import os
        from .sgf import game_to_sgf
        os.makedirs(args.sgf_dir, exist_ok=True)
        for i, rec in enumerate(records):
            path = os.path.join(args.sgf_dir, "game%03d.sgf" % (i + 1))
            with open(path, "w") as f:
                f.write(game_to_sgf(rec.size, rec.moves, rec.red_name, rec.blue_name,
                                    rec.winner, rec.swap))
        out.write("%d SGF files written to %s\n" % (len(records), args.sgf_dir))
    return 0


def cmd_selfplay(args, out):
    red = parse_agent(args.red, args.seed * 2 + 1)
    blue = parse_agent(args.blue, args.seed * 2 + 2)
    rec = play_game(red, blue, args.size, swap=args.swap)
    out.write(rec.transcript() + "\n")
    if args.svg:
        from .svg import board_svg
        title = "%s (red) vs %s (blue): %s wins" % (rec.red_name, rec.blue_name,
                                                   COLOR_NAMES[rec.winner])
        with open(args.svg, "w") as f:
            f.write(board_svg(rec.final_board(), title=title))
        out.write("final board written to %s\n" % args.svg)
    if args.sgf:
        from .sgf import game_to_sgf
        with open(args.sgf, "w") as f:
            f.write(game_to_sgf(rec.size, rec.moves, rec.red_name, rec.blue_name,
                                rec.winner, rec.swap))
        out.write("game written to %s (SGF)\n" % args.sgf)
    return 0


def cmd_play(args, out, inp=input):
    human = RED if args.color == "red" else BLUE
    engine = MCTS(iterations=args.playouts if args.time is None else 10 ** 9,
                  c=args.c, seed=args.seed, time_limit=args.time, rave=args.rave)
    board = HexBoard(args.size, swap=args.swap)
    out.write("You are %s (%s). Enter cells like c3; 'undo' takes back your\n"
              "last move, 'hint' asks the engine, 'quit' stops.\n"
              % (COLOR_NAMES[human],
                 "connect left-right" if human == RED else "connect top-bottom"))
    if args.swap:
        out.write("Swap rule on: Blue may answer Red's first stone with 'swap'.\n")
    while not board.winner:
        out.write(board.ascii() + "\n")
        if board.to_move == human:
            try:
                text = inp("%s> " % COLOR_NAMES[human])
            except EOFError:
                out.write("\n")
                return 0
            text = text.strip()
            if text in ("quit", "exit", "q"):
                return 0
            if text == "undo":
                # Take back the engine's reply and your move before it.
                if len(board.moves) < 2:
                    out.write("nothing to undo\n")
                else:
                    board = HexBoard.from_moves(board.n, board.moves[:-2],
                                                swap=board.swap)
                continue
            if text == "hint":
                hint = MCTS(iterations=args.playouts if args.time is None else 10 ** 9,
                            c=args.c, seed=args.seed, time_limit=args.time,
                            rave=args.rave).search(board)
                out.write("hint: %s (%s)\n" % (
                    cell_name(board.n, hint.move),
                    hint.reason or "est. win %.0f%%" % (100 * hint.win_rate)))
                continue
            try:
                board.play(parse_cell(board.n, text))
            except IllegalMove as exc:
                out.write("illegal move: %s\n" % exc)
        else:
            result = engine.search(board)
            board.play(result.move)
            if result.reason:
                out.write("engine plays %s (%s)\n"
                          % (cell_name(board.n, result.move), result.reason))
            else:
                out.write("engine plays %s (%d playouts, est. win %.0f%%)\n"
                          % (cell_name(board.n, result.move), result.iterations,
                             100 * result.win_rate))
    out.write(board.ascii() + "\n")
    out.write("%s wins! (%s)\n" % (COLOR_NAMES[board.winner].capitalize(),
                                    "you" if board.winner == human else "engine"))
    return 0


SIZE = _int_range(1, 26, what="board size")


def parse_move_list(n, text):
    """Moves like 'c3 d2 swap' (spaces or commas) -> list of cells."""
    return [parse_cell(n, t) for t in text.replace(",", " ").split()]


def cmd_analyze(args, out):
    if args.sgf:
        from .sgf import parse_sgf
        if args.moves:
            raise ValueError("give either --moves or --sgf, not both")
        try:
            with open(args.sgf) as f:
                size, moves, _ = parse_sgf(f.read())
        except (IOError, OSError) as exc:
            raise ValueError("cannot read %s: %s" % (args.sgf, exc))
        swap = args.swap or SWAP in moves
    else:
        size = args.size
        try:
            moves = parse_move_list(size, args.moves or "")
        except IllegalMove as exc:
            raise ValueError("bad move list: %s" % exc)
        swap = args.swap
    if args.at is not None:
        if args.at > len(moves):
            raise ValueError("--at %d is past the end of the game (%d moves)"
                             % (args.at, len(moves)))
        moves = moves[:args.at]
    board = HexBoard(size, swap=swap)
    try:
        for cell in moves:
            board.play(cell)
    except IllegalMove as exc:
        raise ValueError("bad move list: %s" % exc)
    out.write(board.ascii() + "\n")
    if board.winner:
        out.write("game over: %s has won\n" % COLOR_NAMES[board.winner])
        return 0
    result = MCTS(iterations=args.playouts, c=args.c, seed=args.seed, rave=args.rave,
                  bridges=args.bridges).search(board)
    out.write("%s to move; %s\n" % (
        COLOR_NAMES[board.to_move],
        result.reason or "%d playouts in %.2fs" % (result.iterations, result.elapsed)))
    out.write("  move   visits   win%\n")
    for move, visits, rate in result.children[:args.top]:
        out.write("  %-5s %7d  %5.1f%s\n" % (cell_name(board.n, move), visits,
                                             100 * rate,
                                             "  <- best" if move == result.move else ""))
    return 0


def cmd_ladder(args, out):
    suffix = ":rave" if args.rave else ""
    out.write("Budget ladder on %dx%d, %d games per rung, seed %d%s\n"
              % (args.size, args.size, args.games, args.seed,
                 ", RAVE" if args.rave else ""))
    rungs = budget_ladder(args.budgets, args.size, args.games, args.seed, suffix,
                          jobs=args.jobs)
    monotone = True
    for hi, lo, wins, games in rungs:
        elo, low, high = elo_interval(wins, games)
        out.write("%-16s vs %-16s %3d-%-3d  %5.1f%%  Elo %s (95%% CI %s .. %s)\n" % (
            hi, lo, wins, games - wins, 100.0 * wins / games, _fmt_elo(elo),
            _fmt_elo(low), _fmt_elo(high)))
        if wins * 2 < games:
            monotone = False
    out.write("curve is %s\n" % ("monotone" if monotone
                                  else "NOT monotone: a larger budget lost its rung"))
    return 0 if monotone else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python3 -m hexmcts",
        description="Hex with a Monte-Carlo tree search (UCT) engine")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("tournament", help="round-robin between agents")
    p.add_argument("--size", type=SIZE, default=5)
    p.add_argument("--agents", nargs="+", type=_agent_arg,
                   default=["random", "mcts:200", "mcts:2000"],
                   help="agent specs: random, mcts:N, mcts:N:c=X")
    p.add_argument("--games", type=_int_range(1, what="games"), default=10,
                   help="games per pair")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--transcript", help="write every game to this text file")
    p.add_argument("--sgf-dir", metavar="DIR",
                   help="also save every game as DIR/gameNNN.sgf")
    p.add_argument("--quiet", action="store_true", help="no per-game lines")
    p.add_argument("--jobs", type=_int_range(1, what="jobs"), default=1,
                   help="worker processes (results are the same as with 1)")
    p.add_argument("--swap", action="store_true",
                   help="swap (pie) rule: Blue may take over Red's first stone")

    p = sub.add_parser("selfplay", help="play and print one game")
    p.add_argument("--size", type=SIZE, default=7)
    p.add_argument("--red", type=_agent_arg, default="mcts:2000")
    p.add_argument("--blue", type=_agent_arg, default="mcts:2000")
    p.add_argument("--svg", metavar="FILE",
                   help="also write the final board as an SVG image")
    p.add_argument("--sgf", metavar="FILE",
                   help="also write the game as SGF (GM[11], HexGui style)")
    p.add_argument("--swap", action="store_true",
                   help="swap (pie) rule: Blue may take over Red's first stone")
    p.add_argument("--seed", type=int, default=0)

    p = sub.add_parser("ladder", help="win rate of each budget vs the next lower one")
    p.add_argument("--size", type=SIZE, default=7)
    p.add_argument("--budgets", nargs="+", type=_int_range(1, what="budget"),
                   default=[250, 1000, 4000])
    p.add_argument("--games", type=_int_range(1, what="games"), default=10,
                   help="games per rung")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--rave", action="store_true", help="use RAVE agents")
    p.add_argument("--jobs", type=_int_range(1, what="jobs"), default=1,
                   help="worker processes (results are the same as with 1)")

    p = sub.add_parser("analyze", help="rank the moves in a position")
    p.add_argument("--size", type=SIZE, default=7)
    p.add_argument("--moves", default="",
                   help="moves played so far, e.g. 'd4 c5 swap' (red first)")
    p.add_argument("--playouts", type=_int_range(1, what="playouts"), default=5000)
    p.add_argument("--c", type=float, default=1.0, help="UCT exploration constant")
    p.add_argument("--top", type=_int_range(1, what="top"), default=8,
                   help="how many moves to list")
    p.add_argument("--sgf", metavar="FILE", help="read the moves from an SGF file")
    p.add_argument("--at", type=_int_range(0, what="--at"), default=None,
                   help="analyse after this many moves of the game")
    p.add_argument("--rave", type=_int_range(0, what="rave"), default=0,
                   help="RAVE constant k (0 = plain UCT)")
    p.add_argument("--bridges", action="store_true", help="bridge-saving playouts")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--swap", action="store_true", help="swap (pie) rule")

    p = sub.add_parser("play", help="play against the engine")
    p.add_argument("--size", type=SIZE, default=7)
    p.add_argument("--playouts", type=_int_range(1, what="playouts"), default=3000)
    p.add_argument("--c", type=float, default=1.0, help="UCT exploration constant")
    p.add_argument("--color", choices=["red", "blue"], default="red")
    p.add_argument("--time", type=float, default=None,
                   help="seconds per engine move (replaces --playouts)")
    p.add_argument("--rave", type=_int_range(0, what="rave"), default=300,
                   help="RAVE constant k (0 = plain UCT)")
    p.add_argument("--swap", action="store_true",
                   help="swap (pie) rule: Blue may take over Red's first stone")
    p.add_argument("--seed", type=int, default=None)
    return parser


def main(argv=None, out=None):
    out = out or sys.stdout
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "tournament":
            return cmd_tournament(args, out)
        if args.command == "selfplay":
            return cmd_selfplay(args, out)
        if args.command == "play":
            return cmd_play(args, out)
        if args.command == "analyze":
            return cmd_analyze(args, out)
        if args.command == "ladder":
            return cmd_ladder(args, out)
    except ValueError as exc:
        parser.error(str(exc))
    parser.print_help(out)
    return 2
