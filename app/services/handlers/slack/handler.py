from app.constants import Channels
from app.constants.channel_gateways import SlackGateways
from app.services.handlers.abstract_handler import AbstractHandler
from app.services.handlers.slack.slack_app import SlackAppHandler


class SlackHandler(AbstractHandler):
    CHANNEL = Channels.SLACK.value
    PROVIDER_CLASS_MAPPING = {
        SlackGateways.SLACK.value: SlackAppHandler,
    }

    @classmethod
    def gateways_class_mapping(cls):
        return cls.PROVIDER_CLASS_MAPPING
