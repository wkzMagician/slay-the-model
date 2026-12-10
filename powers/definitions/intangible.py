"""
Intangible power for combat effects.
Reduce all damage taken to 1.
"""
from typing import List
from powers.base import Power, StackType
from utils.registry import register
from utils.damage_phase import DamagePhase


@register("power")
class IntangiblePower(Power):
    """Reduce all damage taken to 1."""

    name = "Intangible"
    description = "Reduce all damage taken to 1."
    stack_type = StackType.DURATION
    amount_equals_duration = True
    decays_at_round_end = True
    is_buff = True
    modify_phase = DamagePhase.CAPPING  # Applied last, caps damage to 1
    damage_priority = 75

    def __init__(self, amount: int = 0, duration: int = -1, owner=None):
        turns = amount if amount > 0 else (duration if duration >= 0 else 1)
        super().__init__(amount=turns, duration=turns, owner=owner)
        self.just_applied = True

    def on_turn_end(self):
        from enemies.base import Enemy

        if not isinstance(self.owner, Enemy):
            return
        if self.just_applied:
            self.just_applied = False
            return
        self.tick()

    def on_round_end(self):
        from enemies.base import Enemy

        if not isinstance(self.owner, Enemy):
            self.just_applied = False
            super().on_round_end()
    
    def modify_damage_taken(self, base_damage: int) -> int:
        """Reduce all damage and HP loss to 1."""
        if base_damage > 0:
            return 1
        return base_damage
