"""SVG rendering of a Hex position: a self-contained image of the rhombus
with Red's (left/right) and Blue's (top/bottom) edges, the stones, move
numbers and the winning chain highlighted."""

import math

from .board import EMPTY, RED, BLUE, SWAP, cell_name, transpose

FILL = {EMPTY: "#2b2f3a", RED: "#e5484d", BLUE: "#3e8ef7"}
EDGE = {RED: "#e5484d", BLUE: "#3e8ef7"}


def winning_chain(board):
    """The winner's stones that belong to a chain joining its two edges
    (groups that merely touch one edge are left out), or an empty set."""
    if not board.winner:
        return set()
    n, color, nbrs = board.n, board.winner, board._neighbors
    if color == RED:
        side_a = [r * n for r in range(n)]
        side_b = [r * n + n - 1 for r in range(n)]
    else:
        side_a = list(range(n))
        side_b = [n * (n - 1) + c for c in range(n)]

    def reach(starts):
        seen = {c for c in starts if board.cells[c] == color}
        stack = list(seen)
        while stack:
            cell = stack.pop()
            for nb in nbrs[cell]:
                if nb not in seen and board.cells[nb] == color:
                    seen.add(nb)
                    stack.append(nb)
        return seen

    return reach(side_a) & reach(side_b)


def board_svg(board, radius=22, numbers=True, title=None):
    """Return SVG markup for ``board``.  With ``numbers`` each stone shows
    the move that placed it."""
    n = board.n
    w = math.sqrt(3) * radius
    pad = radius * 2
    width = w * (n + (n - 1) / 2.0) + 2 * pad
    height = radius * (1.5 * (n - 1) + 2) + 2 * pad + (24 if title else 0)
    top = pad + (24 if title else 0)

    def centre(cell):
        r, c = divmod(cell, n)
        return pad + w / 2 + c * w + r * w / 2, top + radius + r * 1.5 * radius

    order = {}
    for i, move in enumerate(board.moves):
        if move == SWAP:
            first = board.moves[0]
            order.pop(first, None)
            order[transpose(n, first)] = i + 1
        else:
            order[move] = i + 1
    chain = winning_chain(board)

    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="Helvetica, Arial, sans-serif">'
           % (width, height, width, height),
           '<rect width="100%" height="100%" fill="#14161c"/>']
    if title:
        out.append('<text x="%d" y="22" fill="#e6e6e6" font-size="15">%s</text>'
                   % (pad, _escape(title)))
    # Edges: thick lines just outside the outer cells.
    x0, y0 = centre(0)
    x1, y1 = centre(n - 1)
    x2, y2 = centre(n * (n - 1))
    x3, y3 = centre(n * n - 1)
    off = radius * 1.1
    lines = [(BLUE, x0 - w / 2, y0 - off, x1 + w / 2, y1 - off),
             (BLUE, x2 - w / 2, y2 + off, x3 + w / 2, y3 + off),
             (RED, x0 - w / 2 - off * 0.6, y0 - radius / 2, x2 - w / 2 - off * 0.6, y2 + radius / 2),
             (RED, x1 + w / 2 + off * 0.6, y1 - radius / 2, x3 + w / 2 + off * 0.6, y3 + radius / 2)]
    for color, ax, ay, bx, by in lines:
        out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                   'stroke-width="6" stroke-linecap="round"/>'
                   % (ax, ay, bx, by, EDGE[color]))
    for cell, value in enumerate(board.cells):
        cx, cy = centre(cell)
        pts = " ".join("%.1f,%.1f" % (cx + radius * math.cos(math.radians(60 * k - 30)),
                                      cy + radius * math.sin(math.radians(60 * k - 30)))
                       for k in range(6))
        stroke = "#ffd166" if cell in chain else "#555b6e"
        sw = 3 if cell in chain else 1
        out.append('<polygon points="%s" fill="%s" stroke="%s" stroke-width="%d">'
                   '<title>%s</title></polygon>'
                   % (pts, FILL[value], stroke, sw, cell_name(n, cell)))
        if numbers and cell in order:
            out.append('<text x="%.1f" y="%.1f" fill="#ffffff" font-size="%d" '
                       'text-anchor="middle">%d</text>'
                       % (cx, cy + radius * 0.3, radius * 0.75, order[cell]))
    for c in range(n):   # column letters above row 1
        cx, cy = centre(c)
        out.append('<text x="%.1f" y="%.1f" fill="#9aa0ad" font-size="12" '
                   'text-anchor="middle">%s</text>' % (cx, cy - radius * 1.9, chr(97 + c)))
    for r in range(n):   # row numbers left of column a
        cx, cy = centre(r * n)
        out.append('<text x="%.1f" y="%.1f" fill="#9aa0ad" font-size="12" '
                   'text-anchor="end">%d</text>' % (cx - w * 1.05, cy + 4, r + 1))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def _escape(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
