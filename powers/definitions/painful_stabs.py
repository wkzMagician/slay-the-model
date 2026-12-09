"""Add a Wound when the holder deals unblocked non-Thorns damage."""
from actions.card import AddCardAction
from cards.colorless.wound import Wound
from engine.runtime_api import add_action
from powers.base import Power, StackType
from utils.registry import register
from utils.types import DamageType


@register("power")
class PainfulStabsPower(Power):
    """Add a Wound to the player's discard pile on an unblocked hit."""

    name = "Painful Stabs"
    description = "When this enemy deals unblocked damage other than Thorns, add a Wound to your discard pile."
    stack_type = StackType.PRESENCE
    is_buff = True

    def __init__(self, amount: int = 0, duration: int = -1, owner=None):
        """
        Args:
            amount: Not used for this power (non-stackable)
            duration: 0 for permanent (doesn't decay)
        """
        super().__init__(amount=amount, duration=duration, owner=owner)

    def on_damage_dealt(self, damage, target, source=None, card=None, damage_type="direct"):
        """React after the holder's damage has been resolved."""
        if self.owner is None or source is not self.owner or damage <= 0 or damage_type == DamageType.THORNS:
            return
        add_action(AddCardAction(card=Wound(), dest_pile="discard_pile", source="enemy"))
