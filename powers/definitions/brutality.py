"""
Brutality power for Ironclad.
At start of your turn, lose 1 HP and draw 1 card.
"""
from engine.runtime_api import add_action, add_actions
from typing import List
from powers.base import Power, StackType
from actions.base import Action
from actions.card import DrawCardsAction
from actions.combat import LoseHPAction
from utils.registry import register


@register("power")
class BrutalityPower(Power):
    """At start of turn, lose HP and draw cards."""

    name = "Brutality"
    description = "At start of your turn, lose 1 HP and draw 1 card."
    stack_type = StackType.INTENSITY
    is_buff = True

    def __init__(self, amount: int = 1, duration: int = -1, owner=None):
        super().__init__(amount=amount, duration=duration, owner=owner)

    def on_turn_start_post_draw(self):
        """Draw the extra cards before paying the combined HP loss."""
        if self.owner is not None and self.amount > 0:
            add_actions([
                DrawCardsAction(count=self.amount),
                LoseHPAction(amount=self.amount, target=self.owner, source=self.owner),
            ])
