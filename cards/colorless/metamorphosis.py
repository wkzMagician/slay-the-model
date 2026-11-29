"""
Colorless Rare Skill card - Metamorphosis
"""
from typing import List
from actions.card_transform import queue_random_cards_in_draw_pile
from cards.base import Card
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class Metamorphosis(Card):
    """Shuffle random Attacks into draw pile, cost 0 this combat, Exhaust"""

    card_type = CardType.SKILL
    rarity = RarityType.RARE

    base_cost = 2
    base_magic = {"cards": 3}
    base_exhaust = True

    upgrade_magic = {"cards": 5}

    def on_play(self, targets: List[Creature] = []):
        super().on_play(targets)
        queue_random_cards_in_draw_pile(self.get_magic_value("cards"), CardType.ATTACK)
