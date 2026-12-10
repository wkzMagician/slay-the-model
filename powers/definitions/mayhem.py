"""
Mayhem power for combat effects.
Play top card of draw pile at start of turn.
"""
from engine.runtime_api import add_action
from actions.autoplay import PlayTopCardAction
from actions.base import LambdaAction
from powers.base import Power, StackType
from utils.registry import register


@register("power")
class MayhemPower(Power):
    """Play top card of draw pile at start of turn."""

    name = "Mayhem"
    description = "Play top card of draw pile at start of turn."
    stack_type = StackType.INTENSITY
    is_buff = True

    def __init__(self, amount: int = 1, duration: int = -1, owner=None):
        super().__init__(amount=amount, duration=duration, owner=owner)

    def on_turn_start(self):
        for _ in range(self.amount):
            add_action(LambdaAction(self._schedule_top_card))

    def _schedule_top_card(self):
        # Choose the target at wrapper execution, then wait for the start-of-turn
        # draws, including any extra opening draws, before extracting the card.
        from engine.game_state import game_state

        if game_state.player is not None:
            game_state.pending_turn_start_actions.append(PlayTopCardAction())
