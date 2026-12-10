"""
Ironclad Uncommon Power card - Flame Barrier
"""
from engine.runtime_api import add_action

from typing import List
from actions.combat import ApplyPowerAction
from cards.base import Card
from entities.creature import Creature
from utils.dynamic_values import get_magic_value
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class FlameBarrier(Card):
    """Gain block, deal damage to enemies that attack"""

    card_type = CardType.POWER
    rarity = RarityType.UNCOMMON

    base_cost = 2
    base_block = 12

    upgrade_block = 16
    
    base_magic = {"counter_attack": 4, "damage": 4}
    upgrade_magic = {"counter_attack": 6, "damage": 6}

    def on_play(self, targets: List[Creature] = []):
        from engine.game_state import game_state

        super().on_play(targets)

        damage_amount = get_magic_value(self, "counter_attack")
        add_action(ApplyPowerAction(power="FlameBarrierPower", target=game_state.player, amount=damage_amount, duration=1))
