"""Defect common attack card - Claw."""

from typing import List

from actions.base import LambdaAction
from cards.base import Card
from engine.runtime_api import add_action
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class Claw(Card):
    card_type = CardType.ATTACK
    rarity = RarityType.COMMON

    base_cost = 0
    base_damage = 3
    upgrade_damage = 5
    base_magic = {"bonus": 2}

    def on_play(self, targets: List[Creature] = []):
        super().on_play(targets)
        add_action(LambdaAction(self._grow_claws))

    def _grow_claws(self):
        from engine.game_state import game_state

        bonus = self.get_magic_value("bonus")
        self._damage += bonus
        for pile_name in ("hand", "draw_pile", "discard_pile"):
            for card in game_state.player.card_manager.get_pile(pile_name):
                if isinstance(card, Claw) and card is not self:
                    card._damage += bonus
