"""Permanent Strength growth at the end of each combat round."""

from actions.combat_status import ApplyPowerAction
from engine.runtime_api import add_action
from powers.base import Power
from powers.definitions.strength import StrengthPower
from utils.registry import register


@register("power")
class GenericStrengthUpPower(Power):
    name = "Strength Up"
    description = "At the end of each round, gain {amount} Strength."

    def local(self, field: str, **kwargs):
        if field == "description":
            kwargs.setdefault("amount", self.amount)
        return super().local(field, **kwargs)

    def on_round_end(self):
        owner = self.owner
        if owner is not None and not owner.is_dead():
            add_action(ApplyPowerAction(StrengthPower(amount=self.amount), owner, source=owner))
