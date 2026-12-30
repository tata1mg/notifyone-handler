"""Slack sends, and the route that checks a provider's settings."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.routes.providers import test as provider_test
from app.services.handlers.slack import slack_app

PROVIDER = slack_app.SlackAppHandler({"SLACK_BOT_TOKEN": "xoxb-test"})


class SlackTest(unittest.IsolatedAsyncioTestCase):

    async def send(self, message="Hi", answer=(200, {"ok": True, "ts": "1.2"}), failure=None):
        request = AsyncMock(return_value=answer, side_effect=failure)
        with patch.object(slack_app.http_client, "request", request):
            response = await PROVIDER.send_notification("#orders", message)
        return response, request

    async def test_text_goes_to_the_channel_with_the_token(self):
        response, request = await self.send()
        self.assertEqual(request.await_args.args, ("POST", "https://slack.com/api/chat.postMessage"))
        self.assertEqual(request.await_args.kwargs["headers"]["Authorization"], "Bearer xoxb-test")
        self.assertEqual(request.await_args.kwargs["data"], {"channel": "#orders", "text": "Hi"})
        self.assertEqual((response.status_code, response.event_id), (200, "1.2"))

    async def test_a_json_template_is_sent_as_written_but_keeps_the_recipient(self):
        message = json.dumps({"text": "t", "blocks": [{"type": "divider"}], "channel": "#other"})
        _, request = await self.send(message)
        self.assertEqual(request.await_args.kwargs["data"],
                         {"text": "t", "blocks": [{"type": "divider"}], "channel": "#orders"})

    async def test_failures_say_why(self):
        for answer, failure, expected in (
                ((200, {"ok": False, "error": "not_in_channel"}), None, "Invite it there"),
                ((200, {"ok": False, "error": "something_new"}), None, "something_new"),
                (None, TimeoutError("slow"), "slow")):
            response, _ = await self.send(answer=answer, failure=failure)
            self.assertEqual(response.status_code, 400)
            self.assertIn(expected, response.error["error"])


class SlackTestRouteTest(unittest.IsolatedAsyncioTestCase):

    async def test_route(self):
        request = SimpleNamespace(json={"unique_identifier": "slack", "to": "#orders"})
        with patch.object(provider_test.ChannelPartners, "refresh_cp_configurations", AsyncMock()), \
                patch.object(provider_test.SlackHandler, "PROVIDERS", {"slack": PROVIDER}), \
                patch.object(slack_app.http_client, "request", AsyncMock(return_value=(200, {"ok": True}))):
            self.assertEqual((await provider_test.test_slack_provider(request)).status, 200)
        response = await provider_test.test_slack_provider(SimpleNamespace(json={}))
        self.assertEqual(response.status, 400)
