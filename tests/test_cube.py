"""The cube as the server draws it, and how to move around in it."""
import unittest

from game.cube import (
    CubeDirection,
    around,
    blast_zone,
    chebyshev,
    in_bounds,
    is_cube,
    manhattan,
    step,
    view_from_event_data,
)
from game.state import TurnState, board_from_event_data

SIZE = (3, 4, 5)
HEAD = (1, 2, 3)


def payload(cells: dict, size=SIZE, head=HEAD, **extra) -> dict:
    """What the server sends about a cube holding `cells`, seen from `head`."""
    levels, rows, cols = size
    level, row, col = head

    data = {
        "game_id": "g", "turn_token": "t", "side": "A", "remaining_moves": 400,
        "levels": levels, "rows": rows, "cols": cols,
        "board_size": "x".join(map(str, size)),
        "head": {"level": level, "row": row, "col": col},
        "board_x": _draw(cells, levels, rows, lambda i, j: (i, j, col)),
        "board_y": _draw(cells, levels, cols, lambda i, j: (i, row, j)),
        "board_z": _draw(cells, rows, cols, lambda i, j: (level, i, j)),
    }
    data["board"] = "\n".join(data[name] for name in ("board_x", "board_y", "board_z"))
    return {**data, **extra}


def _draw(cells: dict, height: int, width: int, place) -> str:
    lines = ("".join(cells.get(place(i, j), " ") for j in range(width)) for i in range(height))
    return "".join(f"|{line}|\n" for line in lines)


class CubeViewTest(unittest.TestCase):
    def test_each_plane_lands_on_its_own_axis(self):
        cells = {HEAD: "A", (0, 1, 3): "4", (2, 2, 0): "5", (1, 0, 0): "X"}
        view = view_from_event_data(payload(cells))
        self.assertEqual({c: m for c, m in view.cells.items() if m != " "}, cells)
        self.assertEqual((view.size, view.head), (SIZE, HEAD))

    def test_a_cell_off_the_three_planes_is_not_in_view(self):
        view = view_from_event_data(payload({HEAD: "A", (0, 0, 0): "4"}))
        self.assertNotIn((0, 0, 0), view.cells)

    def test_literal_drawings(self):
        view = view_from_event_data({
            "levels": 2, "rows": 2, "cols": 3, "head": {"level": 1, "row": 0, "col": 2},
            "board_x": "|5 |\n|A |\n", "board_y": "|  5|\n|aaA|\n", "board_z": "|aaA|\n|7  |\n",
        })
        found = {cell: marker for cell, marker in view.cells.items() if marker != " "}
        self.assertEqual(
            found, {(0, 0, 2): "5", (1, 0, 2): "A", (1, 0, 0): "a", (1, 0, 1): "a", (1, 1, 0): "7"}
        )

    def test_trimmed_lines_are_padded_back(self):
        data = payload({HEAD: "A"})
        data["board_z"] = "||\n||\n|   A|\n||\n"
        self.assertEqual(view_from_event_data(data).cells[(1, 0, 4)], " ")

    def test_flat_payloads_have_no_view(self):
        flat = {"board": "|aaA|\n", "rows": 1, "cols": 3}
        self.assertFalse(is_cube(flat))
        self.assertIsNone(view_from_event_data(flat))

    def test_a_cube_without_a_head_has_no_view(self):
        data = payload({})
        del data["head"]
        self.assertIsNone(view_from_event_data(data))

    def test_the_state_carries_the_view_and_our_level(self):
        data = payload({HEAD: "A", (1, 0, 0): "X"})
        state = TurnState.from_event_data(data)
        self.assertEqual(state.cube.head, HEAD)
        self.assertEqual((state.board.height, state.board.width), SIZE[1:])
        self.assertEqual(board_from_event_data(data).at(0, 0), "X")


class GeometryTest(unittest.TestCase):
    def test_ascend_goes_towards_level_zero(self):
        self.assertEqual(step(HEAD, CubeDirection.ASCEND), (0, 2, 3))
        self.assertEqual(step(HEAD, CubeDirection.DESCEND), (2, 2, 3))

    def test_the_flat_four_stay_on_the_level(self):
        for name, cell in {"up": (1, 1, 3), "down": (1, 3, 3), "left": (1, 2, 2), "right": (1, 2, 4)}.items():
            self.assertEqual(step(HEAD, CubeDirection(name)), cell)

    def test_all_six_faces_are_edges(self):
        self.assertTrue(in_bounds((0, 0, 0), SIZE))
        for cell in [(-1, 0, 0), (3, 0, 0), (0, -1, 0), (0, 4, 0), (0, 0, -1), (0, 0, 5)]:
            self.assertFalse(in_bounds(cell, SIZE))

    def test_distances(self):
        self.assertEqual(manhattan((0, 0, 0), (1, 2, 3)), 6)
        self.assertEqual(chebyshev((0, 0, 0), (1, 2, 3)), 3)

    def test_bombs_reach_the_levels_above_and_below(self):
        self.assertEqual(len(set(around((9, 9, 9), 2))), 125)
        zone = blast_zone({(5, 5, 5): "🧨"})
        self.assertEqual(len(zone), 27)
        self.assertIn((4, 4, 4), zone)
        self.assertNotIn((3, 5, 5), zone)


if __name__ == "__main__":
    unittest.main()
