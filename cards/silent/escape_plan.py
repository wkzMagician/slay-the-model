"""Silent common skill card - Escape Plan."""

from typing import List

from actions.card import DrawCardsAction
from actions.combat import GainBlockAction
from cards.base import Card
from entities.creature import Creature
from utils.dynamic_values import resolve_block_gained
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class EscapePlan(Card):
    """Draw 1 card. If it is a Skill, gain Block."""

    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON

    base_cost = 0
    base_magic = {"block": 3}

    upgrade_magic = {"block": 5}

    def on_play(self, targets: List[Creature] = []):
        from engine.runtime_api import add_action

        add_action(DrawCardsAction(count=1, after_draw=self._gain_block_for_skill))

    def _gain_block_for_skill(self, cards: List[Card]) -> None:
        from engine.game_state import game_state
        from engine.runtime_api import add_action

        player = game_state.player
        if cards[0].card_type == CardType.SKILL:
            block = resolve_block_gained(self.get_magic_value("block"), player)
            add_action(GainBlockAction(block=block, target=player))
