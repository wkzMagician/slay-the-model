"""Orb Walker intentions."""
from engine.runtime_api import add_actions

from actions.card import AddCardAction
from actions.combat import AttackAction
from enemies.intention import Intention
from utils.types import PilePosType


class Laser(Intention):
    """Laser attack - deals damage and adds Burns."""

    def __init__(self, enemy):
        super().__init__("Laser", enemy)
        from engine.game_state import game_state

        self.base_damage = 11 if game_state.ascension >= 2 else 10

    def execute(self):
        """Execute Laser: Deals damage and adds Burns to draw and discard pile."""
        from engine.game_state import game_state
        from cards.colorless import Burn

        add_actions([
            AttackAction(
                damage=self.base_damage,
                target=game_state.player,
                source=self.enemy,
                damage_type="attack",
            ),
            AddCardAction(Burn(), "draw_pile", source="enemy", position=PilePosType.RANDOM),
            AddCardAction(Burn(), "discard_pile", source="enemy"),
        ])


class Claw(Intention):
    """Claw attack - deals damage."""

    def __init__(self, enemy):
        super().__init__("Claw", enemy)
        from engine.game_state import game_state

        self.base_damage = 16 if game_state.ascension >= 2 else 15

    def execute(self):
        """Execute Claw: Deals damage."""
        from engine.game_state import game_state

        from engine.game_state import game_state
        add_actions(
        [
            AttackAction(
                damage=self.base_damage,
                target=game_state.player,
                source=self.enemy,
                damage_type="attack",
            )
        ]
        )
        return
