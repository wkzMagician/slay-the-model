"""
Draw Reduction power for Time Eater boss.
Draw 1 less card at the start of each turn.
"""
from typing import List
from powers.base import Power, StackType
from utils.registry import register


@register("power")
class DrawReductionPower(Power):
    """Draw 1 less card at the start of each turn.
    
    This power reduces the number of cards drawn at the start of turn.
    Used by Time Eater's HeadSlam attack.
    """

    name = "Draw Reduction"
    description = "Draw 1 less card at the start of each turn."
    stack_type = StackType.DURATION
    amount_equals_duration = True
    decays_at_round_end = True
    is_buff = False  # This is a debuff

    def __init__(self, amount: int = 0, duration: int = -1, owner=None):
        turns = amount if amount > 0 else (duration if duration >= 0 else 1)
        super().__init__(amount=turns, duration=turns, owner=owner)
        self.just_applied = True
    
    def get_draw_reduction(self) -> int:
        """Return the number of cards to reduce from draw count.
        """
        return int(self.duration > 0)
