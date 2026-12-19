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
   **0.0% (random) / 45.0% (100 playouts) / 75.0% (500) / 80.0% (2000)**
   — strength is monotone in budget; MCTS(2000) beats MCTS(500)
   13–7 and MCTS(100) 15–5 head-to-head (40-game reruns of 2000 vs 100
   on seeds 1 and 2 give 37–3 and 38–2).

**Scale it must handle**: 11x11 (the tournament standard) and 13x13.
Measured on this machine (Apple Silicon, Python 3.9, pure Python
playouts): **~7,600 playouts/s on 11x11 and ~5,300 on 13x13** at 2000
playouts per search (up from ~4,200 and ~2,900 before playouts drew a
random half of the empty cells instead of shuffling every list). A
full 11x11 self-play game at 500 playouts per move (`selfplay --size 11
--red mcts:500 --blue mcts:500 --seed 0`) took 58 moves in 3.7 s, so a
2000-playout 11x11 game costs roughly 15-20 s and a match of games stays
inside a minutes-scale budget. The bar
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
* Agent spec strings: `random`, `mcts:2000`, `mcts:2000:c=0.4`,
  `mcts:2000:reuse` (keep the subtree for the moves played since the last
  search), `mcts:2000:rave` or `mcts:2000:rave=K` (RAVE), and a per-move
  clock: `mcts::t=0.5` (time only) or `mcts:5000:t=0.5` (whichever ends
  first; timed games are not reproducible from the seed), and
  `mcts:2000:bridge` for bridge-saving playouts
* Bridge-saving playouts: when a playout stone intrudes into a two-cell
  bridge between opponent stones, the opponent answers in the other
  carrier cell. About 2x slower per playout, but on 7x7 (40 games, seed
  3) `mcts:1000:rave:bridge` beat `mcts:1000:rave` 22-18 and the
  equal-time `mcts:2000:rave` 27-13 (Elo -127, 95% CI -240 .. -14 for
  the plain player)
* RAVE / all-moves-as-first statistics, blended into UCT selection with
  weight sqrt(k / (3n + k)). It costs about 1.7x per playout (7x7: 13,200
  vs 7,900 playouts/s) but wins anyway: on 7x7 (40 games, seed 3)
  `mcts:1000:rave` beat `mcts:1000` 37-3 and the equal-time `mcts:1700`
  31-9 (Elo -215, 95% CI -341 .. -89 for plain UCT)
* Seeded round-robin tournaments: cross table, win rates, head-to-head
  Elo differences with 95% Wilson intervals, a Bradley-Terry rating list
  fitted to all games (half-win prior per pair so sweeps stay finite), first-player advantage and a
  full text transcript of every game
* `analyze` ranks the replies in any position given as a move list
* `selfplay` prints one annotated game; `play` lets you play against the
  engine in the terminal
* Optional swap (pie) rule (`--swap` on every command): Blue's first move
  may be `swap`, taking over Red's stone mirrored to (column, row); the
  search treats SWAP as a move at the root and as Blue's reply when Red
  opens
* 28 unit tests, including the strength check: MCTS with 2000 playouts wins
  at least 75% of 20 seeded games against random on 5x5 (in practice 20/20,
  in about 10 s)

## Roadmap

Most remaining milestones attack search efficiency on the tournament
board — each one must land as a steeper win-rate-vs-budget curve on
11x11, measured by the seeded tournament harness above:

* **11x11 budget ladder as a standing benchmark**: `ladder` exists; run
      it at 1000/4000/16000 on 11x11 (hours in pure Python) and record it
* RAVE tuning: the equivalence constant k (default 300) is untuned, and
      AMAF values could seed newly expanded children
* Bridge playouts at scale: confirm the 7x7 result below with more games
      and on 11x11, where they cost 2.2x per playout
* **Playout speed**: profile the flood fill and union-find paths; bar is
      more playouts/s at identical results
* Root parallelism inside one search (tournaments already run games in
      parallel with `--jobs`)
* Tree reuse pays off only at larger budgets: at 1000 playouts on 7x7
      a reusing player inherits ~2 visits per move and scored 22-18
      (not significant); at 5000 on 5x5 it inherits up to ~250
* Swap-aware openings: with `--swap` on, MCTS(1000) as Red still opens
      too strongly and Blue swaps, so Red wins 9/40 instead of 30/40;
      Red's search needs enough visits on Blue's SWAP replies to pick
      balanced openings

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

game   1: random          (red) vs mcts:200        (blue) -> mcts:200 wins in 16 moves
game   2: mcts:200        (red) vs random          (blue) -> mcts:200 wins in 15 moves
game   3: random          (red) vs mcts:200        (blue) -> mcts:200 wins in 14 moves
...
game  60: mcts:2000:c=0.4 (red) vs mcts:2000       (blue) -> mcts:2000:c=0.4 wins in 9 moves

Wins (row agent vs column agent):
                            random         mcts:200        mcts:2000  mcts:2000:c=0.4   total   win%
random                           -                0                0                0    0/30    0.0%
mcts:200                        10                -                0                1   11/30   36.7%
mcts:2000                       10               10                -                5   25/30   83.3%
mcts:2000:c=0.4                 10                9                5                -   24/30   80.0%

Head-to-head Elo difference (first agent minus second):
random          vs mcts:200          0-10  Elo  -inf  (95% CI -inf .. -166)
random          vs mcts:2000         0-10  Elo  -inf  (95% CI -inf .. -166)
random          vs mcts:2000:c=0.4   0-10  Elo  -inf  (95% CI -inf .. -166)
mcts:200        vs mcts:2000         0-10  Elo  -inf  (95% CI -inf .. -166)
mcts:200        vs mcts:2000:c=0.4   1-9   Elo  -382  (95% CI -696 .. -67)
mcts:2000       vs mcts:2000:c=0.4   5-5   Elo    +0  (95% CI -204 .. +204)

Ratings (Bradley-Terry fit to all games, average 0):
 1. mcts:2000        +279
 2. mcts:2000:c=0.4  +253
 3. mcts:200         -80
 4. random           -452

game length: average 10.9 moves (shortest 9, longest 17)
  random          won no games
  mcts:200        wins in 12.9 moves on average
  mcts:2000       wins in 10.4 moves on average
  mcts:2000:c=0.4 wins in 10.4 moves on average

first-player (red) wins: 32/60 (53.3%)
transcript written to samples/tournament_5x5.txt (60 games)
```

Add `--sgf-dir DIR` to also save every game as `DIR/game001.sgf`,
`game002.sgf`, ... for review in a Hex GUI or with `analyze --sgf`.

That run takes about 30 seconds; `--jobs 4` runs games in four worker
processes with byte-identical output (6.6 s instead of 28.4 s here). The results show the expected strength
order: more playouts beat fewer; at 2000 playouts the default `c=1.0` and
a lower exploration constant (`c=0.4`) split their games 5 to 5 on 5x5.

The full console output is in
[`samples/tournament_5x5_console.txt`](samples/tournament_5x5_console.txt)
and every game is in
[`samples/tournament_5x5.txt`](samples/tournament_5x5.txt). An entry looks
like this:

```
=== game 1 ===
5x5 Hex: random (red, left-right) vs mcts:200 (blue, top-bottom)
  1. red  c4
  2. blue e1    (200 playouts, est. win 65%)
  3. red  c3
  4. blue b3    (200 playouts, est. win 61%)
  ...
 16. blue e3    (winning move)
   a b c d e
 1 R . R . B
  2 . . B B .
   3 . B R B B
    4 R . R R B
     5 . . R R B
         (R: left-right, B: top-bottom)
winner: blue (mcts:200) after 16 moves, 0.04s
```

### One self-play game

```
$ python3 -m hexmcts selfplay --size 7 --red mcts:3000 --blue mcts:3000:c=0.4 --seed 1 \
      --svg samples/selfplay_7x7.svg --sgf samples/selfplay_7x7.sgf
...
 21. red  f6    (3000 playouts, est. win 32%)
 22. blue g6    (3000 playouts, est. win 86%)
 23. red  f7    (3000 playouts, est. win 20%)
 24. blue g7    (winning move)
   a b c d e f g
 1 . . . . . . B
  2 . . . R R B B
   3 . R . . R R B
    4 . . B . . . B
     5 . . B . R R B
      6 R R B . . R B
       7 . B R . . R B
           (R: left-right, B: top-bottom)
winner: blue (mcts:3000:c=0.4) after 24 moves, 5.07s
final board written to samples/selfplay_7x7.svg
game written to samples/selfplay_7x7.sgf (SGF)
```

(Saved in [`samples/selfplay_7x7.txt`](samples/selfplay_7x7.txt).) `--svg`
writes the final position as a standalone image with move numbers and
the winning chain outlined: [`samples/selfplay_7x7.svg`](samples/selfplay_7x7.svg).
`--sgf` saves the game as SGF (`GM[11]`, HexGui conventions: Black is
the first player, moves like `c3`, `swap-pieces`), which HexGui and other
Hex tools open: [`samples/selfplay_7x7.sgf`](samples/selfplay_7x7.sgf).
To view the SVG in a browser, run `python3 -m http.server 8000` in the repo
and open http://localhost:8000/samples/selfplay_7x7.svg.

### Budget ladder

Each budget plays the next smaller one (colours alternating). The command
exits with status 1 if a larger budget fails to win at least half its
rung, so it can gate changes to the search:

```
$ python3 -m hexmcts ladder --size 7 --budgets 250 1000 4000 --games 20 --seed 1
Budget ladder on 7x7, 20 games per rung, seed 1
mcts:1000        vs mcts:250          19-1     95.0%  Elo +512 (95% CI +204 .. +819)
mcts:4000        vs mcts:1000         17-3     85.0%  Elo +301 (95% CI +100 .. +503)
curve is monotone
```

(about 85 seconds; add `--rave` to ladder RAVE agents)

### Analyse a position

Give the moves so far (Red first; `swap` is a move when `--swap` is on)
and get the engine's ranking of the replies by visits:

```
$ python3 -m hexmcts analyze --size 7 --moves "d4 c5" --playouts 5000 --top 5
   a b c d e f g
 1 . . . . . . .
  2 . . . . . . .
   3 . . . . . . .
    4 . . . R . . .
     5 . . B . . . .
      6 . . . . . . .
       7 . . . . . . .
           (R: left-right, B: top-bottom)
red to move; 5000 playouts in 0.35s
  move   visits   win%
  g1        207   62.3  <- best
  c3        199   61.8
  f3        187   61.0
  e2        175   60.6
  e6        161   59.6
```

The flat visit counts show how little 5000 uniform playouts separate the
candidates on 7x7, which is what RAVE and better playouts should sharpen.

`--sgf FILE --at N` analyses a saved game after its first N moves, and
`--rave K` / `--bridges` switch the search options on. Here is the
committed sample game before Red's 13th move (Red played d2 in the
game):

```
$ python3 -m hexmcts analyze --sgf samples/selfplay_7x7.sgf --at 12 --playouts 5000 --rave 300 --top 4
...
red to move; 5000 playouts in 0.61s
  move   visits   win%
  d2        265   37.7  <- best
  f1        236   35.6
  c3        236   34.3
  e3        223   35.9
```

### Swap rule

`--swap` turns on the pie rule for `tournament`, `selfplay` and `play`.
It changes the first-move balance a lot on 5x5: in 40 games between
two MCTS(1000) players (seed 5) Red won 30/40 without it and 9/40 with
it.

```
$ python3 -m hexmcts selfplay --size 5 --red mcts:500 --blue mcts:2000 --seed 3 --swap
5x5 Hex (swap rule): mcts:500 (red, left-right) vs mcts:2000 (blue, top-bottom)
  1. red  a4    (500 playouts, est. win 73%)
  2. blue swap  (2000 playouts, est. win 55%)
  3. red  d2    (500 playouts, est. win 64%)
  ...
 11. red  e1    (winning move)
...
winner: red (mcts:500) after 11 moves, 0.49s
```

### Play against the engine

Cells are named by column letter and 1-based row (`c3`). Use
`--color blue` to move second. The engine uses RAVE by default
(`--rave 0` for plain UCT); `--time SECONDS` gives it a clock instead of
a playout count:

```
$ python3 -m hexmcts play --size 7 --time 0.5
...
red> d4
engine plays c4 (3401 playouts, est. win 54%)
```

```
$ python3 -m hexmcts play --size 5 --playouts 2000 --seed 4
You are red (connect left-right). Enter cells like c3; 'undo' takes back your
last move, 'hint' asks the engine, 'quit' stops.
   a b c d e
 1 . . . . .
  2 . . . . .
   3 . . . . .
    4 . . . . .
     5 . . . . .
         (R: left-right, B: top-bottom)
red> c3
engine plays d3 (2000 playouts, est. win 54%)
   a b c d e
 1 . . . . .
  2 . . . . .
   3 . . R B .
    4 . . . . .
     5 . . . . .
         (R: left-right, B: top-bottom)
red> hint
hint: d2 (est. win 59%)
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

Everything runs in the terminal; the only browser-viewable output is the
optional SVG board from `selfplay --svg`.

## Project layout

```
hex-mcts/
├── hexmcts/
│   ├── board.py      # rhombus board, union-find win detection
│   ├── mcts.py       # UCT search with full-board random playouts
│   ├── game.py       # players, transcripts, round-robin harness
│   ├── sgf.py        # SGF export/import (GM[11], HexGui style)
│   ├── svg.py        # SVG board image (move numbers, winning chain)
│   ├── cli.py        # tournament / selfplay / play subcommands
│   └── __main__.py   # python3 -m hexmcts
├── samples/          # committed tournament + self-play transcripts
└── tests/            # unittest suite (board, MCTS, CLI)
```

## License

MIT License. See [LICENSE](LICENSE).
