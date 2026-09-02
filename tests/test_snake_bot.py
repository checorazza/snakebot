import unittest

from bot.matchmaking import ChallengePolicy, parse_names
from bot.snake_bot import SnakeBot
from bot.strategy import Strategy
from client.protocol import Action, Event
from game.direction import Direction


class FakeClient:
    def __init__(self):
        self.sent: list[tuple[str, dict]] = []

    async def send(self, action: str, data: dict) -> None:
        self.sent.append((action, data))


class FixedStrategy(Strategy):
    def __init__(self, direction: Direction = Direction.UP):
        self.direction = direction

    def choose_direction(self, state):
        return self.direction


class FakeHistory:
    def __init__(self):
        self.events: list[tuple[str, dict]] = []
        self.actions: list[tuple[str, dict]] = []
        self.written: list[tuple[str, str, str, str | None]] = []

    def log_event(self, game_id, message):
        self.events.append((game_id, message))

    def log_action(self, game_id, message):
        self.actions.append((game_id, message))

    def write(self, game_id, player_1="?", player_2="?", winner=None):
        self.written.append((game_id, player_1, player_2, winner))


def _make_bot(direction=Direction.UP, on_update=None, challenges=None):
    client = FakeClient()
    history = FakeHistory()
    bot = SnakeBot(
        strategy=FixedStrategy(direction),
        history=history,
        on_update=on_update,
        challenges=challenges,
    )
    bot.bind(client)
    return bot, client, history


class SnakeBotTest(unittest.IsolatedAsyncioTestCase):
    async def test_challenge_is_accepted(self):
        bot, client, _ = _make_bot()

        await bot.handle_event(Event.CHALLENGE, {"challenge_id": "c_1"})

        self.assertEqual(client.sent, [(Action.ACCEPT_CHALLENGE, {"challenge_id": "c_1"})])

    async def test_a_challenge_the_filter_rejects_is_left_unanswered(self):
        # There is no decline action in the protocol, so filtering one out
        # means sending nothing at all -- see bot.matchmaking.
        policy = ChallengePolicy(blocked=parse_names("cobra"))
        bot, client, _ = _make_bot(challenges=policy)

        await bot.handle_event(
            Event.CHALLENGE, {"challenge_id": "c_1", "opponent": "Cobra"}
        )

        self.assertEqual(client.sent, [])

    async def test_a_challenge_the_filter_allows_is_still_accepted(self):
        policy = ChallengePolicy(allowed=parse_names("ana"))
        bot, client, _ = _make_bot(challenges=policy)

        await bot.handle_event(
            Event.CHALLENGE, {"challenge_id": "c_1", "opponent": "ana@x.com"}
        )

        self.assertEqual(client.sent, [(Action.ACCEPT_CHALLENGE, {"challenge_id": "c_1"})])

    async def test_an_allowlist_ignores_a_challenge_with_no_opponent_named(self):
        policy = ChallengePolicy(allowed=parse_names("ana"))
        bot, client, _ = _make_bot(challenges=policy)

        await bot.handle_event(Event.CHALLENGE, {"challenge_id": "c_1"})

        self.assertEqual(client.sent, [])

    async def test_your_turn_sends_the_strategys_move_and_logs_it(self):
        bot, client, history = _make_bot(direction=Direction.LEFT)
        data = {
            "game_id": "g_1",
            "turn_token": "t_1",
            "board": "",
            "side": "A",
            "score_1": 0,
            "score_2": 0,
        }

        await bot.handle_event(Event.YOUR_TURN, data)

        expected_move = {"game_id": "g_1", "turn_token": "t_1", "direction": "left"}
        self.assertEqual(client.sent, [(Action.MOVE, expected_move)])
        self.assertEqual(history.events, [("g_1", {"event": Event.YOUR_TURN, "data": data})])
        self.assertEqual(history.actions, [("g_1", {"action": Action.MOVE, "data": expected_move})])

    async def test_game_over_writes_history_with_players_and_winner(self):
        bot, _, history = _make_bot()
        data = {
            "game_id": "g_1",
            "player_1": "Alice",
            "player_2": "Bob",
            "winner": "Alice",
        }

        await bot.handle_event(Event.GAME_OVER, data)

        self.assertEqual(history.events, [("g_1", {"event": Event.GAME_OVER, "data": data})])
        self.assertEqual(history.written, [("g_1", "Alice", "Bob", "Alice")])

    async def test_game_over_defaults_missing_player_names_and_winner(self):
        bot, _, history = _make_bot()

        await bot.handle_event(Event.GAME_OVER, {"game_id": "g_1"})

        self.assertEqual(history.written, [("g_1", "?", "?", None)])

    async def test_game_over_without_game_id_is_ignored(self):
        bot, client, history = _make_bot()

        await bot.handle_event(Event.GAME_OVER, {})

        self.assertEqual(history.events, [])
        self.assertEqual(history.written, [])
        self.assertEqual(client.sent, [])

    async def test_error_event_does_not_raise_or_send(self):
        bot, client, _ = _make_bot()

        await bot.handle_event(Event.ERROR, {"Error": "boom"})

        self.assertEqual(client.sent, [])

    async def test_list_users_event_is_ignored(self):
        bot, client, history = _make_bot()

        await bot.handle_event(Event.LIST_USERS, {"users": ["a", "b"]})

        self.assertEqual(client.sent, [])
        self.assertEqual(history.events, [])

    async def test_on_update_fires_for_your_turn_and_game_over_only(self):
        seen: list[tuple[str, dict]] = []
        bot, _, _ = _make_bot(on_update=lambda event, data: seen.append((event, data)))
        your_turn_data = {
            "game_id": "g_1",
            "turn_token": "t_1",
            "board": "",
            "side": "A",
            "score_1": 0,
            "score_2": 0,
        }

        await bot.handle_event(Event.CHALLENGE, {"challenge_id": "c_1"})
        await bot.handle_event(Event.YOUR_TURN, your_turn_data)
        await bot.handle_event(Event.GAME_OVER, {"game_id": "g_1"})
        await bot.handle_event(Event.ERROR, {"Error": "boom"})
        await bot.handle_event(Event.LIST_USERS, {"users": []})

        self.assertEqual(
            [event for event, _ in seen],
            [Event.YOUR_TURN, Event.GAME_OVER],
        )

    async def test_no_on_update_hook_does_not_raise(self):
        bot, _, _ = _make_bot(on_update=None)

        await bot.handle_event(Event.CHALLENGE, {"challenge_id": "c_1"})  # just shouldn't raise


if __name__ == "__main__":
    unittest.main()
