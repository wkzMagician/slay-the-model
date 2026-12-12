from actions.combat import GainEnergyAction
from cards.base import Card
import engine.game_state as game_state_module
from engine.runtime_api import add_action
from typing import List
from utils.registry import register
from utils.types import CardType, RarityType, TargetType


@register("card")
class FollowUp(Card):
    card_type = CardType.ATTACK
    target_type = TargetType.ENEMY_SELECT
    rarity = RarityType.COMMON
    base_cost = 1
    base_damage = 7
    upgrade_damage = 11
    text_name = "Follow-Up"
    text_description = "Deal {damage} damage. If the last card played was an Attack, gain 1 Energy."

    def on_play(self, targets: List = []):
        combat = game_state_module.game_state.current_combat
        previous = combat.combat_state.last_played_card if combat is not None else None
        super().on_play(targets)
        if previous is not None and getattr(previous, "card_type", None) == CardType.ATTACK:
            add_action(GainEnergyAction(1))
