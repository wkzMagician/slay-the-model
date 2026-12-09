"""
Vulnerable power for combat effects.
Increases damage taken by 50% per stack.
"""
from typing import Any
from powers.base import Power, StackType
from utils.registry import register
from utils.damage_phase import DamagePhase


@register("power")
class VulnerablePower(Power):
    """Increase damage taken by 50% per stack."""
    
    name = "Vulnerable"
    description = "Increases damage taken by 50% per stack."
    modify_phase = DamagePhase.MULTIPLICATIVE
    stack_type = StackType.DURATION
    decays_at_round_end = True
    amount_equals_duration = True
    is_buff = False  # Debuff - increases damage taken
    
    def __init__(self, amount: int = 0, duration: int = 2, owner=None):
        """
        Args:
            amount: Vulnerable stacks (default 2)
            duration: Duration in turns (default 2)
        """
        if duration < 0 and amount > 0:
            duration = amount
        super().__init__(amount=amount, duration=duration, owner=owner)

    def modify_attack_damage_taken(self, damage: float, attacker, target) -> float:
        from player.player import Player

        if isinstance(target, Player):
            if any(getattr(relic, "idstr", None) == "OddMushroom" for relic in target.relics):
                return damage * 1.25
        elif isinstance(attacker, Player) and any(getattr(relic, "idstr", None) == "PaperPhrog" for relic in attacker.relics):
            return damage * 1.75
        return damage * 1.5