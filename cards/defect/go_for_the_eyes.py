"""Defect common attack card - Go for the Eyes."""

from typing import List

from actions.combat import ApplyPowerAction
from cards.base import Card
from entities.creature import Creature
from powers.definitions.weak import WeakPower
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class GoForTheEyes(Card):
    card_type = CardType.ATTACK
    rarity = RarityType.COMMON

    base_cost = 0
    base_damage = 3
    base_magic = {"weak": 1}
    upgrade_damage = 4
    upgrade_magic = {"weak": 2}

    def on_play(self, targets: List[Creature] = []):
        super().on_play(targets)
        from engine.runtime_api import add_action

        if not targets:
            return
        target = targets[0]
        intention = getattr(target, "current_intention", None)
        if intention is not None and intention.is_attack:
            weak = self.get_magic_value("weak")
            add_action(ApplyPowerAction(WeakPower(amount=weak, duration=weak, owner=target), target))
