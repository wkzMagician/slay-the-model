"""
Poison power for combat effects.
Lose HP at start of turn, then reduce by 1.
"""
from engine.runtime_api import add_action, add_actions
from typing import List
from actions.base import Action
from actions.combat import LoseHPAction
from powers.base import Power, StackType
from utils.registry import register

@register("power")
class PoisonPower(Power):
    """Lose HP at start of turn, then reduce by 1."""
    
    name = "Poison"
    description = "Lose HP at start of turn, then reduce by 1."
    stack_type = StackType.INTENSITY
    amount_equals_duration = True
    is_buff = False  # Debuff - loses HP over time
    
    def __init__(self, amount: int = 0, duration: int = -1, owner=None):
        stacks = amount if amount > 0 else (duration if duration >= 0 else 3)
        super().__init__(amount=stacks, duration=stacks, owner=owner)
        
    def on_turn_start(self):
        if self.owner is None or self.amount <= 0:
            return
        add_actions([LoseHPAction(amount=self.amount, target=self.owner)])
        self.amount -= 1
        if self.amount <= 0:
            self.owner.remove_power(self)

    def on_turn_end(self):
        return
