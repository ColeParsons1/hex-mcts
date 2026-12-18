"""hex-mcts: the game of Hex with a Monte-Carlo tree search (UCT) player.

Modules
-------
board  - N x N rhombus board, union-find win detection
"""

from .board import HexBoard, IllegalMove, EMPTY, RED, BLUE  # noqa: F401

__version__ = "1.0.0"
