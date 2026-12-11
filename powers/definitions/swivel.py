from engine.messages import CardPlayedMessage
from engine.subscriptions import MessagePriority, subscribe
from powers.base import Power
from utils.registry import register
from utils.types import CardType


@register("power")
class SwivelPower(Power):
    name = "Swivel"
    description = "Your next Attack costs 0."

    @subscribe(CardPlayedMessage, priority=MessagePriority.PLAYER_POWER)
    def on_card_play(self, card, targets):
        if card.card_type != CardType.ATTACK or getattr(card, "_is_replay", False):
            return
        self.amount -= 1
        if self.amount <= 0 and self.owner is not None:
            self.owner.remove_power(self)
