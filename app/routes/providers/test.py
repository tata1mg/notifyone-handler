"""Send one email through a configured provider, to check its settings."""
from sanic import Blueprint
from sanic.request import Request

from app.framework.responses import send_error, send_response
from app.services.channel_partners.get_configurations import ChannelPartners
from app.services.handlers.email.handler import EmailHandler

providers_test_bp = Blueprint("test_providers", url_prefix="providers")


@providers_test_bp.route("/email/test", methods=["POST"], name="test_email_provider")
async def test_email_provider(request: Request):
    data = request.json or {}
    missing = [key for key in ("unique_identifier", "to", "sender_address") if not data.get(key)]
    if missing:
        return send_error("Missing: {}".format(", ".join(missing)), 400)

    # The provider may have been added or changed a moment ago.
    await ChannelPartners.refresh_cp_configurations()
    provider = EmailHandler.PROVIDERS.get(data["unique_identifier"])
    if not provider:
        return send_error("No active email provider named {}".format(data["unique_identifier"]), 400)

    sender = {"name": "NotifyOne", "address": data["sender_address"], "reply_to": data["sender_address"]}
    result = await provider.send_notification(
        data["to"], "<p>This is a test email from NotifyOne. Your email provider is working.</p>",
        subject="NotifyOne test email", sender=sender)
    if result.status_code != 200:
        return send_error((result.error or {}).get("error") or "The provider refused the email", 400)
    return send_response({"message": "Test email sent"})
