import json
import logging
from typing import Dict

from app.commons import http
from app.constants.channel_gateways import SlackGateways
from app.framework import http as http_client
from app.framework.settings import CONFIG
from app.services.handlers.notifier import Notifier

logger = logging.getLogger()

TIMEOUT_SECONDS = 20

# What Slack's error codes mean for the person setting it up.
ERRORS = {
    "not_in_channel": "The Slack app is not in that channel. Invite it there",
    "channel_not_found": "Slack has no such channel, or it is private and the app is not in it",
    "invalid_auth": "Slack did not accept the bot token",
    "missing_scope": "The Slack app is missing the chat:write permission",
}


class SlackAppHandler(Notifier):
    """Posts as a Slack app, to any channel or user its bot token can reach."""

    __provider__ = SlackGateways.SLACK.value

    def __init__(self, config: Dict):
        self.config = config

    @staticmethod
    def _payload(to: str, message: str) -> dict:
        """A template that is a JSON object is sent as written, for blocks. Anything else is the text."""
        try:
            content = json.loads(message)
        except ValueError:
            content = None
        if not isinstance(content, dict):
            content = {"text": message}
        # Last, so that a template cannot change who receives it.
        return {**content, "channel": to}

    async def send_notification(self, to: str, message: str, **kwargs) -> http.Response:
        try:
            status, body = await http_client.request(
                "POST", CONFIG.get("SLACK_API_URL", "https://slack.com/api") + "/chat.postMessage",
                headers={"Authorization": "Bearer " + self.config["SLACK_BOT_TOKEN"],
                         "Content-Type": "application/json; charset=utf-8"},
                data=self._payload(to, message), timeout=TIMEOUT_SECONDS)
        except Exception as err:
            return self._failed(str(err) or "Could not reach Slack")
        # Slack answers 200 to a refused message too, and says so in "ok".
        if status != 200 or not body.get("ok"):
            code = body.get("error") or "HTTP {}".format(status)
            return self._failed(ERRORS.get(code, "Slack refused the message: {}".format(code)))
        return http.Response(status_code=200, data={"ts": body.get("ts")}, event_id=body.get("ts"))

    @staticmethod
    def _failed(reason: str) -> http.Response:
        logger.error("Couldn't send to Slack: %s", reason)
        return http.Response(status_code=400, error={"error": reason}, meta=reason)
