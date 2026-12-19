"""SVG board rendering."""

import io
import os
import tempfile
import unittest
import xml.dom.minidom

from hexmcts.board import HexBoard, SWAP
from hexmcts.cli import main
from hexmcts.svg import board_svg, winning_chain


class SvgTests(unittest.TestCase):
    def test_well_formed_with_one_hexagon_per_cell(self):
        b = HexBoard.from_moves(5, [12, 7, 13])
        doc = xml.dom.minidom.parseString(board_svg(b, title="a < b & c"))
        self.assertEqual(len(doc.getElementsByTagName("polygon")), 25)
        texts = [t.firstChild.data for t in doc.getElementsByTagName("text")]
        self.assertIn("a < b & c", texts)
        for label in ("1", "2", "3"):          # move numbers
            self.assertIn(label, texts)

    def test_winning_chain_excludes_side_groups(self):
        # Red wins along row 1; the red stone at a3 touches the left edge
        # but is not part of the connection.
        b = HexBoard.from_rows(["RRR", "BB.", "R.B"])
        self.assertEqual(winning_chain(b), {0, 1, 2})
        self.assertEqual(winning_chain(HexBoard(3)), set())

    def test_swap_moves_number_the_mirrored_stone(self):
        b = HexBoard.from_moves(4, [1, SWAP], swap=True)   # b1 becomes blue a2
        doc = xml.dom.minidom.parseString(board_svg(b))
        numbers = [t.firstChild.data for t in doc.getElementsByTagName("text")
                   if t.getAttribute("font-size") != "12"]
        self.assertEqual(numbers, ["2"])   # one stone, numbered by the swap

    def test_selfplay_writes_svg(self):
        path = os.path.join(tempfile.mkdtemp(), "g.svg")
        out = io.StringIO()
        main(["selfplay", "--size", "4", "--red", "mcts:100", "--blue", "random",
              "--svg", path], out=out)
        self.assertIn("final board written to", out.getvalue())
        with open(path) as f:
            xml.dom.minidom.parseString(f.read())


if __name__ == "__main__":
    unittest.main()
