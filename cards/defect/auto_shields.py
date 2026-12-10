"""Defect uncommon skill card - Auto Shields."""

from typing import List

from cards.base import Card
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class AutoShields(Card):
    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON

    base_cost = 1
    base_block = 11
    upgrade_block = 15

    def on_play(self, targets: List[Creature] = []):
        from engine.game_state import game_state

        if game_state.player.block == 0:
            super().on_play(targets)
