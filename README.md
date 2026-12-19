# hex-mcts

The board game **Hex** with a **Monte-Carlo tree search (UCT)** engine and a
seeded self-play evaluation harness, in pure Python (standard library only).

## The hard system

The core engine is the **UCT search itself**. The hard problem is
*search efficiency*: converting a playout budget into win rate. The board
and rules are plumbing; what must be right is that each doubling of the
budget buys measurably more strength, on the 11x11 tournament board and
at thousands of playouts per move within a time budget.

**How it is scored** — two runnable scores:

1. The statistical gate in the suite:

   ```
   python3 -m unittest discover -s tests -v
   ```

   `StrengthTests.test_mcts_2000_beats_random_on_5x5` requires MCTS(2000)
   to win at least 75% of 20 seeded games against random (last run:
   28/28 tests in 11.3 s, and the strength test passes 20/20 in
   practice). That is the regression floor — any change to the search
   that drops win rate below the gate fails CI.

2. Win-rate-vs-budget curves via the tournament harness (seeded, colours
   alternated, fully reproducible):

   ```
   python3 -m hexmcts tournament --size 5 --agents random mcts:100 mcts:500 mcts:2000 --games 20 --seed 11
   ```

   Last measured run (120 games): overall win rates of
   **0.0% (random) / 36.7% (100 playouts) / 71.7% (500) / 91.7% (2000)**
   — strength is monotone in budget, and MCTS(2000) beats MCTS(500)
   15–5 and MCTS(100) 20–0 head-to-head.

**Scale it must handle**: 11x11 (the tournament standard) and 13x13.
Measured on this machine (Apple Silicon, Python 3.9, pure Python
playouts): **~3,700 playouts/s on 11x11 and ~2,700 on 13x13** at 2000
playouts per search. A full 11x11 self-play game at 500 playouts per
move took 74 moves in 6.7 s, so a 2000-playout 11x11 game costs roughly
40 s and a match of games stays inside a minutes-scale budget. The bar
for future work: on 11x11, the budget curve must keep rising out to
tens of thousands of playouts per move — that (not new features) is
what the roadmap below is cut around.

## Overview

Hex is played on an N x N rhombus of hexagonal cells. Red moves first and
tries to link the left and right edges with an unbroken chain of red
stones; Blue tries to link top and bottom. A game can never end in a draw:
when the board is full, exactly one player has a winning chain.

This project has three layers:

* **`hexmcts/board.py`**: the board. Cells are indexed `r * n + c`, each with
  up to six neighbours. A union-find structure with four virtual edge nodes
  (LEFT, RIGHT, TOP, BOTTOM) detects a win in near-constant time after every
  move.
* **`hexmcts/mcts.py`**: UCT search (selection by UCB1, expansion, random
  playout, backpropagation). Because Hex never draws and playing on after
  a connection never changes the winner, a playout just shuffles the empty
  cells, assigns them in alternating colours and runs one flood fill on the
  full board. That is far cheaper than checking for a win after every
  simulated move.
* **`hexmcts/game.py`**: random and MCTS players, single games with
  annotated transcripts, and a round-robin tournament that alternates colours
  and derives a deterministic seed for every game.

## Features implemented

* N x N Hex board (1 to 26) with legality checks: occupied cell, off board,
  and moves after the game is decided all raise `IllegalMove`
* Incremental union-find win detection (path compression), cross-checked
  against a flood fill on hundreds of random full boards
* UCT MCTS with a configurable playout budget, exploration constant `c`,
  seed and optional time limit; it plays an immediate win without searching,
  blocks a single opponent winning threat outright (`forced block` in
  transcripts) and restricts the search to the threatened cells when there
  are several
* Per-move statistics: visits and estimated win rate for every root move
* Agent spec strings: `random`, `mcts:2000`, `mcts:2000:c=0.4`
* Seeded round-robin tournaments: cross table, win rates, first-player
  advantage and a full text transcript of every game
* `selfplay` prints one annotated game; `play` lets you play against the
  engine in the terminal
* 28 unit tests, including the strength check: MCTS with 2000 playouts wins
  at least 75% of 20 seeded games against random on 5x5 (in practice 20/20,
  in about 10 s)

## Roadmap

Most remaining milestones attack search efficiency on the tournament
board — each one must land as a steeper win-rate-vs-budget curve on
11x11, measured by the seeded tournament harness above:

* **11x11 budget ladder as a standing benchmark**: commit a script that
      runs the budget curve (1000/4000/16000 playouts) on 11x11 and
      fails if win rate is not monotone in budget
* **RAVE / AMAF statistics** to share playout results across moves —
      the classic multiplier on search efficiency
* **Bridge-pattern playout policy** (answer intrusions into two-bridges)
      to make each playout far more informative than uniform random
* **Playout speed**: profile the flood fill and union-find paths; bar is
      more playouts/s at identical results
* **Tree reuse between moves** and root parallelism via `multiprocessing`
* **Elo estimation from tournament results**, with confidence intervals,
      so budget changes are scored in one number
* Swap (pie) rule to neutralise the first-move advantage (needed for fair
      11x11 evaluation, since red currently wins the majority)

## Requirements

* Python 3.9 or newer. Standard library only, nothing to install.

## How to run

All commands run from the repository root.

### Tests

```
$ python3 -m unittest discover -s tests -v
...
test_takes_immediate_win (test_mcts.MCTSTests) ... ok
test_mcts_2000_beats_random_on_5x5 (test_mcts.StrengthTests)
Seeded: MCTS(2000 playouts) wins >= 75% of 20 games vs random. ... ok

----------------------------------------------------------------------
Ran 28 tests in 10.166s

OK
```

### Round-robin tournament

Each pair of agents plays `--games` games, swapping colours every game.
The same seed always reproduces the same games.

```
$ python3 -m hexmcts tournament --size 5 --agents random mcts:200 mcts:2000 mcts:2000:c=0.4 \
      --games 10 --seed 7 --transcript samples/tournament_5x5.txt
Round robin on 5x5, 10 games per pair, seed 7
agents: random, mcts:200, mcts:2000, mcts:2000:c=0.4

game   1: random          (red) vs mcts:200        (blue) -> mcts:200 wins in 12 moves
game   2: mcts:200        (red) vs random          (blue) -> mcts:200 wins in 17 moves
game   3: random          (red) vs mcts:200        (blue) -> mcts:200 wins in 18 moves
...
game  60: mcts:2000:c=0.4 (red) vs mcts:2000       (blue) -> mcts:2000:c=0.4 wins in 9 moves

Wins (row agent vs column agent):
                            random         mcts:200        mcts:2000  mcts:2000:c=0.4   total   win%
random                           -                0                0                0    0/30    0.0%
mcts:200                        10                -                0                1   11/30   36.7%
mcts:2000                       10               10                -                3   23/30   76.7%
mcts:2000:c=0.4                 10                9                7                -   26/30   86.7%

first-player (red) wins: 34/60 (56.7%)
transcript written to samples/tournament_5x5.txt (60 games)
```

That run takes about 30 seconds. The results show the expected strength
order: more playouts beat fewer, and on 5x5 a lower exploration constant
(`c=0.4`) beats the default `c=1.0` at the same budget, 7 games to 3.

The full console output is in
[`samples/tournament_5x5_console.txt`](samples/tournament_5x5_console.txt)
and every game is in
[`samples/tournament_5x5.txt`](samples/tournament_5x5.txt). An entry looks
like this:

```
=== game 1 ===
5x5 Hex: random (red, left-right) vs mcts:200 (blue, top-bottom)
  1. red  c4
  2. blue c2    (200 playouts, est. win 57%)
  3. red  c3
  4. blue e3    (200 playouts, est. win 65%)
  ...
 12. blue a5    (winning move)
   a b c d e
 1 R . R B .
  2 . . B . .
   3 . B R . B
    4 R B R . .
     5 B . R . .
         (R: left-right, B: top-bottom)
winner: blue (mcts:200) after 12 moves, 0.05s
```

### One self-play game

```
$ python3 -m hexmcts selfplay --size 7 --red mcts:3000 --blue mcts:3000:c=0.4 --seed 1
...
 13. red  b7    (3000 playouts, est. win 21%)
 14. blue a7    (winning move)
   a b c d e f g
 1 . . . R B . R
  2 . . R B . . .
   3 . . B R . . .
    4 . . B . . . .
     5 . R B R . . .
      6 . B . . . . .
       7 B R . . . . .
           (R: left-right, B: top-bottom)
winner: blue (mcts:3000:c=0.4) after 14 moves, 4.10s
```

(Saved in [`samples/selfplay_7x7.txt`](samples/selfplay_7x7.txt).)

### Play against the engine

Cells are named by column letter and 1-based row (`c3`). Use
`--color blue` to move second.

```
$ python3 -m hexmcts play --size 5 --playouts 2000 --seed 4
You are red (connect left-right). Enter cells like c3; 'quit' to stop.
   a b c d e
 1 . . . . .
  2 . . . . .
   3 . . . . .
    4 . . . . .
     5 . . . . .
         (R: left-right, B: top-bottom)
red> c3
engine plays c4 (2000 playouts, est. win 47%)
   a b c d e
 1 . . . . .
  2 . . . . .
   3 . . R . .
    4 . . B . .
     5 . . . . .
         (R: left-right, B: top-bottom)
red> quit
```

### Library use

```python
from hexmcts import HexBoard, MCTS

board = HexBoard(7)
board.play(24)                      # red takes the centre (d4)
result = MCTS(iterations=3000, c=0.5, seed=1).search(board)
print(result.move, result.win_rate) # blue's reply and its estimated win rate
board.play(result.move)
print(board.ascii())
```

This project runs entirely in the terminal and has no browser output.

## Project layout

```
hex-mcts/
├── hexmcts/
│   ├── board.py      # rhombus board, union-find win detection
│   ├── mcts.py       # UCT search with full-board random playouts
│   ├── game.py       # players, transcripts, round-robin harness
│   ├── cli.py        # tournament / selfplay / play subcommands
│   └── __main__.py   # python3 -m hexmcts
├── samples/          # committed tournament + self-play transcripts
└── tests/            # unittest suite (board, MCTS, CLI)
```

## License

MIT License. See [LICENSE](LICENSE).
