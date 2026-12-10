"""Constricted power for combat effects."""
from engine.runtime_api import add_action
from actions.combat_damage import DealDamageAction
from powers.base import Power, StackType
from utils.registry import register
from utils.types import DamageType


@register("power")
class ConstrictedPower(Power):
    """Take damage equal to the constricted amount at end of turn."""

    name = "Constricted"
    description = "At the end of your turn, take damage equal to Constricted."
    stack_type = StackType.INTENSITY
    is_buff = False

    def __init__(self, amount: int = 10, duration: int = -1, owner=None, source=None):
        super().__init__(amount=amount, duration=duration, owner=owner)
        self.source = source

    def on_turn_end(self):
        super().on_turn_end()
        if self.amount > 0 and self.owner is not None:
            add_action(DealDamageAction(
                self.amount, target=self.owner, source=getattr(self, "source", None),
                damage_type=DamageType.THORNS,
            ))
