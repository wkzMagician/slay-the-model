"""Hex adds Dazed to the draw pile when the owner plays a non-Attack."""

from actions.card_lifecycle import AddCardAction
from engine.runtime_api import add_actions
from powers.base import Power
from utils.registry import register
from utils.types import CardType, PilePosType


@register("power")
class HexPower(Power):
    name = "Hex"
    is_buff = False
    is_debuff = True

    def __init__(self, amount: int = 1, owner=None):
        super().__init__(amount=amount, owner=owner)

    def get_description(self) -> str:
        return f"Whenever you play a non-Attack card, shuffle {self.amount} Dazed into your draw pile."

    def on_card_play(self, card, targets) -> None:
        from cards.colorless.dazed import Dazed

        if card.card_type != CardType.ATTACK:
            add_actions([
                AddCardAction(card=Dazed(), dest_pile="draw_pile", position=PilePosType.RANDOM)
                for _ in range(self.amount)
            ])
