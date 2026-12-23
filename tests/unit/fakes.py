"""Stand-ins for the provider HTTP responses and the status logger."""
import json
from unittest.mock import AsyncMock


class FakeHTTPResponse:
    def __init__(self, status, body):
        self.status = status
        self.body = body

    async def text(self):
        return self.body if isinstance(self.body, str) else json.dumps(self.body)

    async def json(self):
        return self.body


class FakeLogger:
    """Works as the `async with logger as log` context the handlers use."""

    def __init__(self):
        self.log = AsyncMock()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False
