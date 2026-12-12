"""Temporarily prevents Block from cards."""

from powers.base import Power, StackType
from utils.damage_phase import DamagePhase
from utils.registry import register


@register("power")
class NoBlockPower(Power):
    """Set card Block to zero after other modifiers."""

    name = "No Block"
    description = "Cannot gain block."
    stack_type = StackType.DURATION
    is_buff = False
    modify_phase = DamagePhase.CAPPING

    def __init__(self, amount: int = 0, duration: int = 2, owner=None):
        """
        Args:
            amount: Not used (power is binary)
            duration: Duration in turns (default 2)
        """
        super().__init__(amount=amount, duration=duration, owner=owner)
    
    def modify_block_gained(self, base_block: int) -> int:
        return 0
