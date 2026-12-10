"""Defect rare skill card - Reinforced Body."""

from typing import List

from actions.combat import GainBlockAction
from cards.base import COST_X, Card
from entities.creature import Creature
from utils.dynamic_values import resolve_block_gained
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class ReinforcedBody(Card):
    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON

    base_cost = COST_X
    base_magic = {"block": 7}
    upgrade_magic = {"block": 9}

    def on_play(self, targets: List[Creature] = []):
        from engine.game_state import game_state
        from engine.runtime_api import add_actions

        x_value = self.get_effective_x()
        if x_value <= 0:
            return
        player = game_state.player
        block = resolve_block_gained(self.get_magic_value("block"), player)
        add_actions([GainBlockAction(block=block, target=player, card=self) for _ in range(x_value)])
