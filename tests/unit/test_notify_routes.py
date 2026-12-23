"""The /push/notify and /whatsapp/notify routes accept what Core sends."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.routes.push import notify as push_route
from app.routes.whatsapp import notify as whatsapp_route

COMMON = {"event_id": 1, "event_name": "e", "app_name": "a", "notification_log_id": 7}
SENT = (
    SimpleNamespace(__provider__="fake"),
    SimpleNamespace(status_code=200, data={}, error=None, event_id="1", meta={}),
)


class NotifyRouteTest(unittest.IsolatedAsyncioTestCase):
    async def test_push(self):
        payload = dict(COMMON, push_data={
            "title": "t", "body": "b", "registered_devices": [{"register_id": "d1"}]})
        with patch.object(push_route.PushHandler, "notify", AsyncMock(return_value=SENT)) as notify:
            response = await push_route.notify(SimpleNamespace(json=payload))

        self.assertEqual(response.status, 200)
        sent = notify.await_args.kwargs
        self.assertEqual((sent["to"], sent["message"], sent["title"]), (["d1"], "b", "t"))
        self.assertEqual(sent["log_info"].log_id, 7)

    async def test_whatsapp(self):
        payload = dict(COMMON, mobile="9999999999", template="order", body_values=["A1"])
        with patch.object(whatsapp_route.WhatsappHandler, "notify", AsyncMock(return_value=SENT)) as notify:
            response = await whatsapp_route.notify(SimpleNamespace(json=payload))

        self.assertEqual(response.status, 200)
        to, data = notify.await_args.args
        self.assertEqual((to, data["template"], data["body_values"]), ("9999999999", "order", ["A1"]))
        self.assertEqual(notify.await_args.kwargs["log_info"].log_id, 7)


if __name__ == "__main__":
    unittest.main()
