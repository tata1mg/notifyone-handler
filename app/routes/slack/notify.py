from sanic import Blueprint
from sanic.request import Request

from app.commons.logging.types import LogRecord
from app.framework.responses import send_response
from app.services.handlers.slack.handler import SlackHandler

slack_notify_bp = Blueprint("notify_slack", url_prefix="slack")


@slack_notify_bp.route("/notify", methods=["POST"], name="notify_slack")
async def notify(request: Request):
    data = request.json
    to = data.pop("to")
    message = data.pop("message")
    log_info = LogRecord(log_id=data.pop("notification_log_id", "-1"))
    provider, response = await SlackHandler.notify(to, message, log_info=log_info, **data)
    return send_response(
        data={
            "status": response.status_code,
            "message": response.data or response.error,
            "operator": {"name": provider.__provider__, "event_id": response.event_id},
            "meta": response.meta,
        },
        status_code=response.status_code,
    )
