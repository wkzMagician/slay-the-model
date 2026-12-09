"""
Rupture power for Ironclad.
Whenever you lose HP from a card, gain Strength.
"""
from engine.runtime_api import add_action
from typing import Any
from powers.base import Power, StackType
from actions.combat import ApplyPowerAction
from utils.registry import register


@register("power")
class RupturePower(Power):
    """Whenever you lose HP from a card, gain 1/2 Strength."""

    name = "Rupture"
    description = "Whenever you lose HP from a card, gain Strength."
    stack_type = StackType.INTENSITY
    is_buff = True
    requires_owner_as_hp_loss_target = True

    def __init__(self, amount: int = 1, duration: int = -1, owner=None):
        """
        Args:
            amount: Strength to gain when HP is lost (default 1)
            duration: -1 for permanent
        """
        super().__init__(amount=amount, duration=-1, owner=owner)

    def on_any_hp_lost(self, amount: int, source: Any = None, card: Any = None):
        from powers.definitions.strength import StrengthPower

        if amount > 0 and self.owner is not None and source is self.owner:
            add_action(ApplyPowerAction(StrengthPower(amount=self.amount, owner=self.owner), self.owner))
