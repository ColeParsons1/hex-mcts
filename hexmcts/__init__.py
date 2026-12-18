"""hex-mcts: the game of Hex with a Monte-Carlo tree search (UCT) player.

Modules
-------
board  - N x N rhombus board, union-find win detection
mcts   - UCT search with full-board random playouts
game   - players, games, transcripts and round-robin tournaments
cli    - command-line interface (``python3 -m hexmcts``)
"""

from .board import HexBoard, IllegalMove, EMPTY, RED, BLUE  # noqa: F401
from .mcts import MCTS  # noqa: F401

__version__ = "1.0.0"
