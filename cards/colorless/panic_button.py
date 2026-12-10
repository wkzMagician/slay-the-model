"""
Colorless Uncommon Skill card - Panic Button
"""
from engine.runtime_api import add_action

from typing import List
from actions.combat import ApplyPowerAction
from cards.base import Card
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class PanicButton(Card):
    """Gain block, can't gain block for 2 turns, Exhaust"""

    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON

    base_cost = 0
    base_block = 30
    base_exhaust = True
    base_magic = {"turns": 2}

    upgrade_block = 40
    upgrade_magic = {"turns": 2}

    def on_play(self, targets: List[Creature] = []):
        from engine.game_state import game_state

        super().on_play(targets)

        add_action(ApplyPowerAction(
            power="NoBlock",
            target=game_state.player,
            duration=self.get_magic_value("turns"),
        ))
