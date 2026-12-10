"""
Ironclad Common Skill card - War Cry
"""
from engine.runtime_api import add_action

from typing import List
from actions.card import ChooseMoveCardAction
from cards.base import Card
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class WarCry(Card):
    """Draw cards and put a card on top of draw pile"""

    card_type = CardType.SKILL
    rarity = RarityType.COMMON

    base_cost = 0
    base_exhaust = True
    base_draw = 1

    upgrade_draw = 2

    def on_play(self, targets: List[Creature] = []):
        super().on_play(targets)
        add_action(ChooseMoveCardAction(src="hand", dst="draw_pile", amount=1))
