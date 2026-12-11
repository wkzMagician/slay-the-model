"""Defect common skill card - Recursion."""

from typing import List

from actions.orb import EvokeOrbAction
from cards.base import Card
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class Recursion(Card):
    card_type = CardType.SKILL
    rarity = RarityType.COMMON

    base_cost = 1
    upgrade_cost = 0

    def on_play(self, targets: List[Creature] = []):
        from engine.runtime_api import add_action

        add_action(EvokeOrbAction(index=0, rechannel=True))
