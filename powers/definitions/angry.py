"""Strength gained by a creature when an attack costs it HP."""
from actions.combat import ApplyPowerAction
from engine.runtime_api import add_action
from powers.base import Power, StackType
from powers.definitions.strength import StrengthPower
from utils.registry import register


@register("power")
class AngryPower(Power):
    name = "Angry"
    description = "When attacked and dealt damage, gain {amount} Strength."
    is_buff = True
    stack_type = StackType.INTENSITY

    def on_physical_attack_taken(self, damage: int, source=None, card=None, damage_type="physical"):
        if damage > 0 and self.owner is not None and not self.owner.is_dead():
            add_action(ApplyPowerAction(StrengthPower(amount=self.amount), self.owner))
