"""Hex board on an N x N rhombus with union-find win detection.

Cells are indexed ``r * n + c`` (row ``r`` from the top, column ``c`` from
the left).  Each cell touches up to six neighbours::

    (r-1, c)  (r-1, c+1)
    (r, c-1)  (r, c+1)
    (r+1, c-1) (r+1, c)

RED moves first and tries to connect the LEFT and RIGHT edges; BLUE tries
to connect the TOP and BOTTOM edges.  Four virtual nodes (one per edge)
are joined into the union-find structure, so a win is detected in near
constant time after every move: red has won once the LEFT and RIGHT
virtual nodes share a root.
"""

EMPTY, RED, BLUE = 0, 1, 2

# Pseudo-move for the swap (pie) rule: Blue's first move may take over
# Red's opening stone, mirrored across the short diagonal so it serves
# Blue's top-bottom goal.
SWAP = -1
COLOR_NAMES = {EMPTY: "empty", RED: "red", BLUE: "blue"}
COLOR_CHARS = {EMPTY: ".", RED: "R", BLUE: "B"}


def other(color):
    """Return the opposing colour."""
    return BLUE if color == RED else RED


class IllegalMove(ValueError):
    """Raised for out-of-range moves, occupied cells or moves after a win."""


_NEIGHBOR_CACHE = {}


def neighbor_table(n):
    """Return ``table[cell] -> tuple of neighbour cells`` for size ``n``."""
    if n not in _NEIGHBOR_CACHE:
        table = []
        for r in range(n):
            for c in range(n):
                out = []
                for dr, dc in ((-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0)):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < n and 0 <= cc < n:
                        out.append(rr * n + cc)
                table.append(tuple(out))
        _NEIGHBOR_CACHE[n] = table
    return _NEIGHBOR_CACHE[n]


def transpose(n, cell):
    """Mirror a cell across the a1-to-corner diagonal: (r, c) -> (c, r)."""
    r, c = divmod(cell, n)
    return c * n + r


_BRIDGE_CACHE = {}


def bridge_table(n):
    """``table[x] -> tuple of (other, a, b)``: for every bridge whose
    two-cell carrier is {x, other}, the stones a and b it would join.
    Two cells form a bridge when they are not adjacent and share exactly
    two neighbours (the carrier)."""
    if n not in _BRIDGE_CACHE:
        nbrs = neighbor_table(n)
        sets = [set(t) for t in nbrs]
        table = [[] for _ in range(n * n)]
        for a in range(n * n):
            for b in range(a + 1, n * n):
                if b in sets[a]:
                    continue
                common = sets[a] & sets[b]
                if len(common) == 2:
                    x, y = sorted(common)
                    table[x].append((y, a, b))
                    table[y].append((x, a, b))
        _BRIDGE_CACHE[n] = [tuple(t) for t in table]
    return _BRIDGE_CACHE[n]


def cell_name(n, cell):
    """Human-readable coordinate: column letter + 1-based row, e.g. 'c2'.
    The swap pseudo-move is named 'swap'."""
    if cell == SWAP:
        return "swap"
    r, c = divmod(cell, n)
    return "%s%d" % (chr(ord("a") + c), r + 1)


def parse_cell(n, text):
    """Parse 'c2' (column letter, 1-based row) into a cell index, or
    'swap' into the SWAP pseudo-move."""
    text = text.strip().lower()
    if text == "swap":
        return SWAP
    if len(text) < 2 or not text[0].isalpha() or not text[1:].isdigit():
        raise IllegalMove("cannot parse cell %r" % text)
    c = ord(text[0]) - ord("a")
    r = int(text[1:]) - 1
    if not (0 <= r < n and 0 <= c < n):
        raise IllegalMove("cell %r is off the %dx%d board" % (text, n, n))
    return r * n + c


class HexBoard(object):
    """Mutable Hex position.

    ``play(cell)`` places a stone for the side to move, updates the
    union-find structure and the winner.  ``copy()`` is cheap enough for
    tree search.
    """

    def __init__(self, n=11, swap=False):
        if n < 1 or n > 26:
            raise ValueError("board size must be in 1..26")
        self.n = n
        self.swap = swap            # swap (pie) rule enabled
        self.cells = [EMPTY] * (n * n)
        self.to_move = RED
        self.winner = EMPTY
        self.moves = []
        size = n * n
        # Virtual edge nodes.
        self.LEFT, self.RIGHT, self.TOP, self.BOTTOM = size, size + 1, size + 2, size + 3
        self._parent = list(range(size + 4))
        self._neighbors = neighbor_table(n)

    # -- union-find ----------------------------------------------------------

    def _find(self, x):
        parent = self._parent
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:  # path compression
            parent[x], x = root, parent[x]
        return root

    def _union(self, a, b):
        ra, rb = self._find(a), self._find(b)
        if ra != rb:
            self._parent[ra] = rb

    def connected(self, a, b):
        return self._find(a) == self._find(b)

    # -- moves --------------------------------------------------------------

    def can_swap(self):
        """True when Blue may answer Red's first stone with SWAP."""
        return self.swap and len(self.moves) == 1 and not self.winner

    def legal_moves(self):
        if self.winner:
            return []
        moves = [i for i, v in enumerate(self.cells) if v == EMPTY]
        if self.can_swap():
            moves.append(SWAP)
        return moves

    def is_legal(self, cell):
        if cell == SWAP:
            return self.can_swap()
        return (not self.winner and isinstance(cell, int)
                and 0 <= cell < len(self.cells) and self.cells[cell] == EMPTY)

    def _play_swap(self):
        if not self.can_swap():
            raise IllegalMove("swap is only allowed as Blue's first move "
                              "when the swap rule is on")
        first = self.moves[0]
        n = self.n
        self.cells = [EMPTY] * (n * n)
        self._parent = list(range(n * n + 4))
        self.cells[transpose(n, first)] = BLUE
        self._connect(transpose(n, first), BLUE)
        self.moves.append(SWAP)
        self.to_move = RED
        return self.winner

    def _connect(self, cell, color):
        n = self.n
        r, c = divmod(cell, n)
        if color == RED:
            if c == 0:
                self._union(cell, self.LEFT)
            if c == n - 1:
                self._union(cell, self.RIGHT)
        else:
            if r == 0:
                self._union(cell, self.TOP)
            if r == n - 1:
                self._union(cell, self.BOTTOM)
        for nb in self._neighbors[cell]:
            if self.cells[nb] == color:
                self._union(cell, nb)

    def play(self, cell):
        """Place a stone for the side to move.  Returns the winner (or EMPTY)."""
        if self.winner:
            raise IllegalMove("game is already over (%s won)" % COLOR_NAMES[self.winner])
        if cell == SWAP:
            return self._play_swap()
        if not isinstance(cell, int) or not 0 <= cell < len(self.cells):
            raise IllegalMove("cell %r is off the board" % (cell,))
        if self.cells[cell] != EMPTY:
            raise IllegalMove("cell %s is occupied" % cell_name(self.n, cell))
        color = self.to_move
        self.cells[cell] = color
        self.moves.append(cell)
        self._connect(cell, color)
        if color == RED and self.connected(self.LEFT, self.RIGHT):
            self.winner = RED
        elif color == BLUE and self.connected(self.TOP, self.BOTTOM):
            self.winner = BLUE
        self.to_move = other(color)
        return self.winner

    def copy(self):
        b = HexBoard.__new__(HexBoard)
        b.n = self.n
        b.swap = self.swap
        b.cells = list(self.cells)
        b.to_move = self.to_move
        b.winner = self.winner
        b.moves = list(self.moves)
        b.LEFT, b.RIGHT, b.TOP, b.BOTTOM = self.LEFT, self.RIGHT, self.TOP, self.BOTTOM
        b._parent = list(self._parent)
        b._neighbors = self._neighbors
        return b

    @classmethod
    def from_moves(cls, n, moves, swap=False):
        board = cls(n, swap=swap)
        for m in moves:
            board.play(m)
        return board

    @classmethod
    def from_rows(cls, rows, to_move=None):
        """Build a position from strings like ``["R.B", ".R.", "B.R"]``.

        Stones are placed without alternation checks (useful for tests);
        the side to move defaults to whoever has fewer stones (RED on ties).
        """
        n = len(rows)
        board = cls(n)
        reds, blues = [], []
        for r, row in enumerate(rows):
            row = row.replace(" ", "")
            if len(row) != n:
                raise ValueError("row %d has length %d, expected %d" % (r, len(row), n))
            for c, ch in enumerate(row.upper()):
                if ch == "R":
                    reds.append(r * n + c)
                elif ch == "B":
                    blues.append(r * n + c)
                elif ch != ".":
                    raise ValueError("bad cell character %r" % ch)
        for color, cells in ((RED, reds), (BLUE, blues)):
            for cell in cells:
                board.to_move = color
                board.winner = EMPTY
                board.play(cell)
        board.moves = []
        if to_move is None:
            to_move = RED if len(reds) <= len(blues) else BLUE
        board.to_move = to_move
        board.winner = EMPTY
        if board.connected(board.LEFT, board.RIGHT):
            board.winner = RED
        elif board.connected(board.TOP, board.BOTTOM):
            board.winner = BLUE
        return board

    # -- display -------------------------------------------------------------

    def ascii(self):
        """Render the rhombus with each row shifted right by half a cell."""
        n = self.n
        cols = " ".join(chr(ord("a") + c) for c in range(n))
        lines = ["   " + cols]
        for r in range(n):
            row = " ".join(COLOR_CHARS[self.cells[r * n + c]] for c in range(n))
            lines.append("%s%2d %s" % (" " * r, r + 1, row))
        lines.append(" " * n + "    (R: left-right, B: top-bottom)")
        return "\n".join(lines)

    def __repr__(self):
        return "HexBoard(n=%d, moves=%d, to_move=%s, winner=%s)" % (
            self.n, len(self.moves), COLOR_NAMES[self.to_move], COLOR_NAMES[self.winner])


def full_board_winner(n, cells, neighbors=None):
    """Winner of a completely filled board (exactly one side always wins).

    Flood-fills from RED's left edge; RED wins iff the fill reaches the
    right edge, otherwise BLUE has a top-bottom chain (the Hex theorem).
    """
    if neighbors is None:
        neighbors = neighbor_table(n)
    stack = [r * n for r in range(n) if cells[r * n] == RED]
    seen = set(stack)
    last_col = n - 1
    while stack:
        cell = stack.pop()
        if cell % n == last_col:
            return RED
        for nb in neighbors[cell]:
            if nb not in seen and cells[nb] == RED:
                seen.add(nb)
                stack.append(nb)
    return BLUE
