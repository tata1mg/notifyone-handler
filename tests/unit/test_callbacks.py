"""Delivery callbacks from providers are mapped to SUCCESS or FAILED."""
import unittest
from unittest.mock import patch

from app.service_clients.callback_handler import CallbackLogger
from app.services.handlers.email.sparkpost import SparkPostHandler
from app.services.handlers.sms.plivo_manager import PlivoHandler
from app.services.handlers.sms.sms_country_manager import SMSCountryHandler
from app.services.handlers.whatsapp.interakt import InteraktHandler
from tests.unit.fakes import FakeLogger


class CallbackTest(unittest.IsolatedAsyncioTestCase):
    async def statuses(self, handler, payload):
        logger = FakeLogger()
        with patch.object(CallbackLogger, "logger", logger):
            await handler.handle_callback(payload)
        return [c.kwargs["extras"]["status"] for c in logger.log.await_args_list]

    async def test_sms_country(self):
        for code, expected in (("3", "SUCCESS"), ("2", "FAILED"), ("7", "UNKNOWN")):
            payload = {"args": {"status": [code], "jobno": ["1"]}}
            self.assertEqual(await self.statuses(SMSCountryHandler, payload), [expected])

    async def test_plivo(self):
        for status, expected in (("delivered", "SUCCESS"), ("Failed", "FAILED")):
            payload = {"body": {"Status": [status], "MessageUUID": ["u"], "ErrorCode": ["1"]}}
            self.assertEqual(await self.statuses(PlivoHandler, payload), [expected])

    async def test_sparkpost_batch_skips_events_without_a_type(self):
        events = [{"msys": {"message_event": {"type": t, "transmission_id": "1"}}}
                  for t in ("delivery", None, "bounce")]
        statuses = await self.statuses(SparkPostHandler, {"body": events})
        self.assertEqual(statuses, ["SUCCESS", "FAILED"])

    async def test_interakt(self):
        payload = {"body": {"type": "message_api_failed", "data": {"message": {"id": "w"}}}}
        self.assertEqual(await self.statuses(InteraktHandler, payload), ["FAILED"])


if __name__ == "__main__":
    unittest.main()
