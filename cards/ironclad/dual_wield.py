"""Ironclad uncommon skill card - Dual Wield."""

from typing import List

from actions.card import ChooseCopyCardAction
from cards.base import Card
from engine.runtime_api import add_action
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class DualWield(Card):
    """Add copies of one attack or power in hand."""

    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON
    base_cost = 1
    base_magic = {"copies": 1}
    upgrade_magic = {"copies": 2}

    def on_play(self, targets: List[Creature] = []):
        add_action(ChooseCopyCardAction(
            pile="hand",
            copies=self.get_magic_value("copies"),
            card_types=[CardType.ATTACK, CardType.POWER],
        ))
