"""Provider priority and failover in AbstractHandler."""
import unittest
from unittest.mock import AsyncMock

from app.commons.http import Response
from app.services.handlers.abstract_handler import AbstractHandler
from tests.unit.fakes import FakeLogger

OK = Response(status_code=200, data={"ok": True})
FAIL = Response(status_code=400, error={"error": "nope"})


class Provider:
    def __init__(self, config):
        self.send_notification = AsyncMock(return_value=config["response"])


def make_handler(responses, priority=None, dynamic_priority=None):
    class Handler(AbstractHandler):
        CHANNEL = "sms"

        @classmethod
        def gateways_class_mapping(cls):
            return {"FAKE": Provider}

    Handler.update_configuration({
        "default_priority": priority or list(responses),
        "dynamic_priority": dynamic_priority,
        "gateways": [
            {"unique_identifier": name, "gateway": "FAKE", "configuration": {"response": response}}
            for name, response in responses.items()
        ],
    })
    Handler.logger = FakeLogger()
    return Handler


def calls(handler):
    return {name: p.send_notification.await_count for name, p in handler.PROVIDERS.items()}


class GatewaySelectionTest(unittest.IsolatedAsyncioTestCase):
    async def test_stops_at_first_success(self):
        handler = make_handler({"a": OK, "b": OK})
        provider, response = await handler.notify("99", "hi")
        self.assertIs(provider, handler.PROVIDERS["a"])
        self.assertIs(response, OK)
        self.assertEqual(calls(handler), {"a": 1, "b": 0})

    async def test_fails_over_to_next_provider_and_logs_each_attempt(self):
        handler = make_handler({"a": FAIL, "b": OK})
        provider, response = await handler.notify("99", "hi")
        self.assertIs(provider, handler.PROVIDERS["b"])
        self.assertIs(response, OK)
        attempts = [c.kwargs["extras"]["attempt_number"] for c in handler.logger.log.await_args_list]
        self.assertEqual(attempts, [0, 1])

    async def test_returns_last_failure_when_all_fail(self):
        handler = make_handler({"a": FAIL, "b": FAIL})
        provider, response = await handler.notify("99", "hi")
        self.assertIs(provider, handler.PROVIDERS["b"])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(calls(handler), {"a": 1, "b": 1})

    async def test_default_priority_sets_the_order(self):
        handler = make_handler({"a": OK, "b": OK}, priority=["b", "a"])
        await handler.notify("99", "hi")
        self.assertEqual(calls(handler), {"a": 0, "b": 1})

    async def test_dynamic_priority_sees_request_data(self):
        rule = "['b', 'a'] if data['app_name'] == 'vip' else ['a', 'b']"
        handler = make_handler({"a": OK, "b": OK}, dynamic_priority=rule)
        await handler.notify("99", "hi", app_name="vip")
        self.assertEqual(calls(handler), {"a": 0, "b": 1})

    async def test_broken_dynamic_priority_falls_back_to_default(self):
        handler = make_handler({"a": OK, "b": OK}, dynamic_priority="data['missing']")
        await handler.notify("99", "hi")
        self.assertEqual(calls(handler), {"a": 1, "b": 0})


if __name__ == "__main__":
    unittest.main()
