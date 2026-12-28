import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Dict

from app.commons import aws, email, http
from app.constants.channel_gateways import EmailGateways
from app.services.handlers.notifier import Notifier

logger = logging.getLogger()

TIMEOUT_SECONDS = 20


class SmtpHandler(Notifier):
    """Sends through any SMTP server."""

    __provider__ = EmailGateways.SMTP.value

    def __init__(self, config: Dict):
        self.config = config

    async def send_notification(self, to: str, message: str, **kwargs) -> http.Response:
        try:
            recipients = email.Recipients(to, kwargs.get("cc"), kwargs.get("bcc"))
            mail = await self._build(recipients, message, kwargs["subject"], kwargs["sender"], kwargs.get("files"))
            # smtplib blocks, so it gets a thread of its own.
            await asyncio.get_running_loop().run_in_executor(
                None, self._deliver, mail, recipients.to + recipients.cc + recipients.bcc)
        except Exception as err:
            logger.error("Couldn't send email using SMTP: %s", err)
            return http.Response(status_code=400, error={"error": str(err)}, meta=str(err))
        message_id = mail["Message-ID"]
        return http.Response(status_code=200, data={"message_id": message_id}, event_id=message_id)

    @staticmethod
    async def _build(recipients, body, subject, sender, files) -> EmailMessage:
        mail = EmailMessage()
        mail["Subject"] = subject
        mail["From"] = formataddr((sender.get("name") or "", sender["address"]))
        mail["To"] = ", ".join(recipients.to)
        if recipients.cc:
            mail["Cc"] = ", ".join(recipients.cc)
        if sender.get("reply_to"):
            mail["Reply-To"] = sender["reply_to"]
        mail["Message-ID"] = make_msgid(domain=sender["address"].rpartition("@")[2] or None)
        mail.set_content(body, subtype="html")
        for file in files or []:
            _, content = await aws.get_file_details(file["url"])
            mail.add_attachment(content, maintype="application", subtype="octet-stream", filename=file["filename"])
        return mail

    def _deliver(self, mail: EmailMessage, recipients: list):
        host, port = self.config["SMTP_HOST"], int(self.config["SMTP_PORT"])
        security = self.config.get("SMTP_SECURITY") or "starttls"
        if security == "tls":
            server = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT_SECONDS, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(host, port, timeout=TIMEOUT_SECONDS)
        with server:
            if security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if self.config.get("SMTP_USERNAME"):
                server.login(self.config["SMTP_USERNAME"], self.config.get("SMTP_PASSWORD") or "")
            server.send_message(mail, to_addrs=recipients)
