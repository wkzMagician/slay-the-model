"""
Ironclad Uncommon Skill card - Sentinel
"""
from engine.runtime_api import add_action
from actions.combat import GainEnergyAction
from cards.base import Card
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class Sentinel(Card):
    """Gain 5/8 block. On exhausted, gain 2/3 energy"""

    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON

    base_cost = 1
    base_block = 5

    upgrade_block = 8

    base_magic = {"energy_on_exhaust": 2, "energy": 2}
    upgrade_magic = {"energy_on_exhaust": 3, "energy": 3}

    def on_exhaust(self):
        """Gain energy when this card is exhausted."""
        add_action(GainEnergyAction(energy=self.get_magic_value("energy_on_exhaust")))
