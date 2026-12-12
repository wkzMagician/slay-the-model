"""
Ironclad Uncommon Skill card - Power Through
"""
from engine.runtime_api import add_actions

from typing import List
from actions.card import AddCardAction
from actions.combat import GainBlockAction
from cards.base import Card
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class PowerThrough(Card):
    """Gain block, add a 2 Wound card to hand"""

    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON

    base_cost = 1
    base_block = 15

    upgrade_block = 20

    def on_play(self, targets: List[Creature] = []):
        from engine.game_state import game_state
        from cards.colorless import Wound
        from utils.dynamic_values import resolve_card_value

        add_actions([
            AddCardAction(card=Wound(), dest_pile="hand"),
            AddCardAction(card=Wound(), dest_pile="hand"),
            GainBlockAction(block=resolve_card_value(self, "block"), target=game_state.player),
        ])
