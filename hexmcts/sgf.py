"""Hex games in SGF (Smart Game Format, GM[11]) in the style HexGui
uses: Black is the first player (Red here, left-right), moves are cell
names such as ``c3`` and the swap is written ``swap-pieces``."""

import re

from .board import RED, BLUE, SWAP, cell_name, parse_cell, IllegalMove


def _escape(text):
    return text.replace("\\", "\\\\").replace("]", "\\]")


def game_to_sgf(size, moves, red_name="red", blue_name="blue", winner=None,
                swap=False):
    """SGF text for a game.  ``winner`` (RED/BLUE) sets RE[B+]/RE[W+]."""
    props = ["FF[4]", "GM[11]", "SZ[%d]" % size, "AP[hex-mcts]",
             "PB[%s]" % _escape(red_name), "PW[%s]" % _escape(blue_name)]
    if winner in (RED, BLUE):
        props.append("RE[%s+]" % ("B" if winner == RED else "W"))
    if swap:
        props.append("C[swap rule on]")
    nodes = ["(;" + "".join(props)]
    for i, move in enumerate(moves):
        colour = "B" if i % 2 == 0 else "W"
        text = "swap-pieces" if move == SWAP else cell_name(size, move)
        nodes.append(";%s[%s]" % (colour, text))
    return "".join(nodes) + ")\n"


_PROP = re.compile(r"([A-Z]+)((?:\[(?:[^\]\\]|\\.)*\])+)")
_VALUE = re.compile(r"\[((?:[^\]\\]|\\.)*)\]")


def parse_sgf(text):
    """Return ``(size, moves, info)`` from the main line of a Hex SGF.
    ``info`` holds the PB/PW/RE strings when present.  Raises ValueError
    for non-Hex games or malformed moves."""
    text = text.strip()
    if not text.startswith("(;"):
        raise ValueError("not an SGF game (expected '(;')")
    size, moves, info = 11, [], {}
    # Properties are read in order over the whole main line, so ';' or ')'
    # inside a value (a comment, a player name) cannot split a node.
    for prop, values in _PROP.findall(text[2:]):
        vals = [re.sub(r"\\(.)", r"\1", v) for v in _VALUE.findall(values)]
        if prop == "GM" and vals[0] != "11":
            raise ValueError("SGF game type GM[%s] is not Hex (GM[11])" % vals[0])
        elif prop == "SZ":
            size = int(vals[0].split(":")[0])
        elif prop in ("PB", "PW", "RE"):
            info[prop] = vals[0]
        elif prop in ("B", "W"):
            expected = "B" if len(moves) % 2 == 0 else "W"
            if prop != expected:
                raise ValueError("move %d should be %s, found %s"
                                 % (len(moves) + 1, expected, prop))
            value = vals[0].strip().lower()
            if value in ("swap-pieces", "swap-sides", "swap"):
                moves.append(SWAP)
            else:
                try:
                    moves.append(parse_cell(size, value))
                except IllegalMove as exc:
                    raise ValueError("bad SGF move %r: %s" % (value, exc))
    return size, moves, info
