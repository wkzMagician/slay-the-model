"""Taskmaster intentions - Act 2 Elite enemy."""
from typing import TYPE_CHECKING

from actions.base import Action
from actions.card import AddCardAction
from actions.combat import ApplyPowerAction, AttackAction
from enemies.intention import Intention
from engine.runtime_api import add_actions

if TYPE_CHECKING:
    from enemies.act2.taskmaster import Taskmaster


class ScouringWhip(Intention):
    """Attack, add Wounds to the discard pile, then gain Strength at A18."""

    def __init__(self, enemy: "Taskmaster"):
        super().__init__("Scouring Whip", enemy)
        self.base_damage = 7

    def execute(self) -> None:
        from cards.colorless import Wound
        from engine.game_state import game_state

        ascension = game_state.ascension
        wound_count = 3 if ascension >= 18 else 2 if ascension >= 3 else 1
        actions: list[Action] = [
            AttackAction(self.base_damage, game_state.player, self.enemy, "attack"),
        ]
        actions.extend(AddCardAction(Wound(), "discard_pile", source="enemy") for _ in range(wound_count))
        if ascension >= 18:
            actions.append(ApplyPowerAction(power="Strength", amount=1, target=self.enemy, source=self.enemy))
        add_actions(actions)
