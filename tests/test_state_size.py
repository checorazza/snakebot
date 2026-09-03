"""How `TurnState` reads the board's shape out of a `your_turn` payload.

The board is dealt per match now (each side 12-20, not necessarily
square), and the server states the shape in a `board_size` field. Earlier
payloads carried the same thing as separate `rows`/`cols` integers, and
every match in `logs/` is in that older shape -- so both have to work.
"""
import unittest

from game.state import TurnState

_BOARD = "|aaA  |\n|  *  |\n|Bbb  |"


def _payload(**extra) -> dict:
    data = {
        "game_id": "g_9f",
        "turn_token": "t_01",
        "board": _BOARD,
        "side": "A",
        "player_1": "beto@x.com",
        "score_1": 0,
        "player_2": "ana@x.com",
        "score_2": 0,
        "remaining_moves": 300,
    }
    data.update(extra)
    return data


class BoardSizeTest(unittest.TestCase):
    def test_board_size_field_shapes_the_board(self):
        state = TurnState.from_event_data(_payload(board_size="3x5"))

        self.assertEqual((state.board.height, state.board.width), (3, 5))

    def test_a_non_square_board_is_read_rows_first(self):
        # "3x5" is three rows of five, not five rows of three.
        state = TurnState.from_event_data(_payload(board_size="3x5"))

        self.assertEqual(state.board.height, 3)
        self.assertEqual(state.board.width, 5)

    def test_legacy_rows_and_cols_still_work(self):
        state = TurnState.from_event_data(_payload(rows=3, cols=5))

        self.assertEqual((state.board.height, state.board.width), (3, 5))

    def test_board_size_wins_over_legacy_fields(self):
        state = TurnState.from_event_data(_payload(board_size="3x5", rows=99, cols=99))

        self.assertEqual((state.board.height, state.board.width), (3, 5))

    def test_no_declared_size_leaves_the_board_string_in_charge(self):
        state = TurnState.from_event_data(_payload())

        self.assertEqual((state.board.height, state.board.width), (3, 5))

    def test_an_unreadable_size_falls_back_rather_than_raising(self):
        state = TurnState.from_event_data(_payload(board_size="ancho por alto"))

        self.assertEqual((state.board.height, state.board.width), (3, 5))

    def test_nonsense_legacy_fields_are_ignored(self):
        state = TurnState.from_event_data(_payload(rows="3", cols=None))

        self.assertEqual((state.board.height, state.board.width), (3, 5))

    def test_a_trimmed_board_is_rescued_by_the_declared_size(self):
        trimmed = _payload(board="|aaA|\n|  *|\n|Bbb|", board_size="3x5")

        state = TurnState.from_event_data(trimmed)

        self.assertEqual((state.board.height, state.board.width), (3, 5))


class ExampleMatchTest(unittest.TestCase):
    """The payload exactly as the brief spells it out, minus the elided
    board, so the field names stay pinned to the real thing."""

    def test_reads_the_documented_your_turn_event(self):
        data = {
            "board": _BOARD,
            "remaining_moves": 300,
            "board_size": "3x5",
            "side": "A",
            "player_1": "beto@x.com",
            "score_1": 0,
            "player_2": "ana@x.com",
            "score_2": 0,
            "game_id": "g_9f",
            "turn_token": "t_01",
        }

        state = TurnState.from_event_data(data)

        self.assertEqual(state.game_id, "g_9f")
        self.assertEqual(state.turn_token, "t_01")
        self.assertEqual(state.side, "A")
        self.assertEqual(state.remaining_moves, 300)
        self.assertEqual((state.board.height, state.board.width), (3, 5))


if __name__ == "__main__":
    unittest.main()
