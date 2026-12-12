"""
Colorless Rare Skill card - Secret Technique
"""
from engine.runtime_api import add_action

from typing import List
from actions.card import ChooseMoveCardAction
from cards.base import Card
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class SecretTechnique(Card):
    """Put Skill from draw pile into hand, Exhaust"""

    card_type = CardType.SKILL
    rarity = RarityType.RARE

    base_cost = 0
    base_exhaust = True
    upgrade_exhaust = False

    def on_play(self, targets: List[Creature] = []):
        from engine.game_state import game_state

        super().on_play(targets)

        if game_state.player and hasattr(game_state.player, "card_manager"):
            add_action(ChooseMoveCardAction(
                src="draw_pile",
                dst="hand",
                amount=1,
                filter_card_type=CardType.SKILL
            ))
