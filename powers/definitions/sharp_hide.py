"""Sharp Hide power for The Guardian defensive mode."""

from engine.runtime_api import add_action
from actions.combat import DealDamageAction
from powers.base import Power, StackType
from utils.registry import register
from utils.types import CardType, DamageType


@register("power")
class SharpHidePower(Power):
    """Reflect damage when attacked."""

    name = "SharpHide"
    description = "Whenever you play an Attack, take {amount} damage."
    observes_all_player_card_plays = True
    stack_type = StackType.INTENSITY
    is_buff = True

    def on_card_play(self, card, targets):
        from engine.game_state import game_state

        if card.card_type == CardType.ATTACK and self.owner is not None:
            add_action(DealDamageAction(
                damage=self.amount,
                target=game_state.player,
                source=self.owner,
                damage_type=DamageType.THORNS,
            ))
