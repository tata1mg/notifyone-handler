import asyncio
from typing import List

from app.commons.logging.sqs import SQSAioLogger
from app.constants.config import Config
from app.framework.sqs import SQSHandler, SQSQueue
from app.pubsub.sqs_handler.sqs_handler import (EmailSqsHandler,
                                                PushSqsHandler, SlackSqsHandler,
                                                SMSSqsHandler,
                                                WhatsappSqsHandler)
from app.service_clients.callback_handler import CallbackLogger
from app.services.handlers.email.handler import EmailHandler
from app.services.handlers.push.handler import PushHandler
from app.services.handlers.slack.handler import SlackHandler
from app.services.handlers.sms.handler import SmsHandler
from app.services.handlers.whatsapp.handler import WhatsappHandler


class Initialize:
    config = Config.get_config()
    sqs_event_mapping = {
        "SMS": SMSSqsHandler,
        "EMAIL": EmailSqsHandler,
        "PUSH": PushSqsHandler,
        "WHATSAPP": WhatsappSqsHandler,
        "SLACK": SlackSqsHandler,
    }

    @classmethod
    async def initialize_sqs_subscribers(cls):
        """
        Initialize only enabled subscribers here.
        Out of all the available subscribers in the code we will enable only those subscribers that are listed in the
        service config (config.ENABLED_CHANNELS list)
        """
        enabled_channels = cls.config.get("ENABLED_CHANNELS")
        if not enabled_channels:
            raise Exception("Enable at least one channel")
        for channel, handler_class in cls.sqs_event_mapping.items():
            if channel not in enabled_channels:
                continue
            sqs = cls.config.get("SQS", {})
            auth = cls.config.get("SQS_AUTH", {})
            channel_config = sqs.get("SUBSCRIBE", {}).get(channel, {})
            max_no_of_messages = channel_config.get("MAX_MESSAGE", 5)
            queue_name = channel_config.get("QUEUE_NAME")
            subscribers_count = channel_config.get("SUBSCRIBERS_COUNT", 1)

            sqs_handler = handler_class()

            subscribers: List[SQSQueue] = []
            for _ in range(subscribers_count):
                queue = SQSQueue(auth)
                await queue.connect(queue_name)
                subscribers.append(queue)

            cls.create_subscribers(subscribers, sqs_handler, max_no_of_messages)

    @classmethod
    def create_subscribers(
        cls, subscribers: List[SQSQueue], handler: SQSHandler, max_messages: int
    ):
        for subscriber in subscribers:
            asyncio.create_task(subscriber.consume(handler, max_messages))

    @classmethod
    def initialize_handlers(cls, logger):
        SmsHandler.initialize(log=logger)
        EmailHandler.initialize(log=logger)
        PushHandler.initialize(log=logger)
        WhatsappHandler.initialize(log=logger)
        SlackHandler.initialize(log=logger)

    @classmethod
    def initialize_callback_logger(cls, logger):
        CallbackLogger.init(logger=logger)

    @classmethod
    def initialize_service_startup_dependencies(cls):
        sqs = cls.config.get("SQS", {})
        auth = cls.config.get("SQS_AUTH", {})
        logging = sqs.get("PUBLISH", {}).get("LOGGING", {})
        logger = SQSAioLogger({"SQS": auth, **logging})

        cls.initialize_handlers(logger)
        cls.initialize_callback_logger(logger)
