import json
import unittest
from unittest import mock

from websockets.exceptions import ConnectionClosed

from client.websocket_client import RECONNECT_DELAY_SECONDS, WebSocketClient


class FakeConnection:
    """Feeds pre-scripted `recv()` results; raises the given exception (or
    StopAsyncIteration by default) once they're exhausted, so `_listen`'s
    `while True` loop has a deterministic point to stop at in tests."""

    def __init__(self, messages, exhausted_exception=None):
        self._messages = list(messages)
        self.sent: list[str] = []
        self._exhausted_exception = exhausted_exception or StopAsyncIteration()

    async def send(self, message: str) -> None:
        self.sent.append(message)

    async def recv(self) -> str:
        if not self._messages:
            raise self._exhausted_exception
        return self._messages.pop(0)


class SendTest(unittest.IsolatedAsyncioTestCase):
    async def test_raises_before_a_connection_is_established(self):
        client = WebSocketClient("wss://example", on_event=mock.AsyncMock())

        with self.assertRaises(RuntimeError):
            await client.send("move", {"direction": "up"})

    async def test_serializes_action_and_data_as_json(self):
        client = WebSocketClient("wss://example", on_event=mock.AsyncMock())
        connection = FakeConnection([])
        client._connection = connection

        await client.send("move", {"direction": "up"})

        self.assertEqual(connection.sent, [json.dumps({"action": "move", "data": {"direction": "up"}})])


class ListenTest(unittest.IsolatedAsyncioTestCase):
    async def test_dispatches_parsed_events_to_on_event(self):
        seen = []

        async def on_event(event, data):
            seen.append((event, data))

        client = WebSocketClient("wss://example", on_event=on_event)
        client._connection = FakeConnection(
            [json.dumps({"event": "your_turn", "data": {"n": 1}})]
        )

        with self.assertRaises(StopAsyncIteration):
            await client._listen()

        self.assertEqual(seen, [("your_turn", {"n": 1})])

    async def test_skips_messages_without_an_event_field(self):
        seen = []

        async def on_event(event, data):
            seen.append((event, data))

        client = WebSocketClient("wss://example", on_event=on_event)
        client._connection = FakeConnection(
            [json.dumps({"data": {"n": 1}}), json.dumps({"event": "your_turn", "data": {"n": 2}})]
        )

        with self.assertRaises(StopAsyncIteration):
            await client._listen()

        self.assertEqual(seen, [("your_turn", {"n": 2})])

    async def test_defaults_missing_data_to_an_empty_dict(self):
        seen = []

        async def on_event(event, data):
            seen.append((event, data))

        client = WebSocketClient("wss://example", on_event=on_event)
        client._connection = FakeConnection([json.dumps({"event": "your_turn"})])

        with self.assertRaises(StopAsyncIteration):
            await client._listen()

        self.assertEqual(seen, [("your_turn", {})])

    async def test_a_handler_exception_does_not_stop_later_messages(self):
        calls = []

        async def on_event(event, data):
            calls.append(data["n"])
            if data["n"] == 1:
                raise ValueError("boom")

        client = WebSocketClient("wss://example", on_event=on_event)
        client._connection = FakeConnection(
            [
                json.dumps({"event": "your_turn", "data": {"n": 1}}),
                json.dumps({"event": "your_turn", "data": {"n": 2}}),
            ]
        )

        with self.assertRaises(StopAsyncIteration):
            await client._listen()

        self.assertEqual(calls, [1, 2])


class RunForeverTest(unittest.IsolatedAsyncioTestCase):
    async def test_reconnects_after_a_dropped_connection_then_stops_on_keyboard_interrupt(self):
        connect_calls = []

        class FakeConnectContext:
            def __init__(self, connection):
                self._connection = connection

            async def __aenter__(self):
                return self._connection

            async def __aexit__(self, *exc_info):
                return False

        def fake_connect(url):
            connect_calls.append(url)
            if len(connect_calls) == 1:
                # first connection: immediately looks dropped
                return FakeConnectContext(
                    FakeConnection([], exhausted_exception=ConnectionClosed(None, None))
                )
            # second connection: stop the whole run_forever loop cleanly
            raise KeyboardInterrupt()

        client = WebSocketClient("wss://example", on_event=mock.AsyncMock())

        with mock.patch("client.websocket_client.websockets.connect", side_effect=fake_connect), \
             mock.patch("client.websocket_client.asyncio.sleep", new=mock.AsyncMock()) as fake_sleep:
            await client.run_forever()

        self.assertEqual(len(connect_calls), 2)
        fake_sleep.assert_awaited_once_with(RECONNECT_DELAY_SECONDS)
        self.assertIsNone(client._connection)

    async def test_an_unexpected_exception_is_also_recovered_from(self):
        connect_calls = []

        def fake_connect(url):
            connect_calls.append(url)
            if len(connect_calls) == 1:
                raise RuntimeError("something went wrong")
            raise KeyboardInterrupt()

        client = WebSocketClient("wss://example", on_event=mock.AsyncMock())

        with mock.patch("client.websocket_client.websockets.connect", side_effect=fake_connect), \
             mock.patch("client.websocket_client.asyncio.sleep", new=mock.AsyncMock()) as fake_sleep:
            await client.run_forever()

        self.assertEqual(len(connect_calls), 2)
        fake_sleep.assert_awaited_once_with(RECONNECT_DELAY_SECONDS)


if __name__ == "__main__":
    unittest.main()
