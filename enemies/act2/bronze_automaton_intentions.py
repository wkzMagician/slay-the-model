"""Bronze Automaton intentions."""
from engine.runtime_api import add_action, add_actions

from typing import List
from enemies.intention import Intention
from actions.combat import (
    AttackAction,
    GainBlockAction,
    ApplyPowerAction,
    AddEnemyAction,
)


class SpawnOrbs(Intention):
    """Summon 2 Bronze Orbs."""

    def __init__(self, enemy):
        super().__init__("Spawn Orbs", enemy)

    def execute(self) -> None:
        """Summon 2 Bronze Orb minions."""
        from enemies.act2.bronze_orb import BronzeOrb

        add_actions([AddEnemyAction(BronzeOrb(), position=position) for position in (-300, 200)])
class Flail(Intention):
    """Attack twice."""

    def __init__(self, enemy):
        super().__init__("Flail", enemy)
        from engine.game_state import game_state

        self.base_damage = 8 if game_state.ascension >= 4 else 7
        self.hits = 2

    def execute(self) -> None:
        """Deal damage to player twice."""
        from engine.game_state import game_state
        actions = []
        for _ in range(self.hits):
            actions.append(
                AttackAction(self.base_damage, game_state.player, self.enemy, "attack")
            )
        from engine.game_state import game_state
        add_actions(actions)
class Boost(Intention):
    """Gain Strength and Block."""

    def __init__(self, enemy):
        super().__init__("Boost", enemy)
        from engine.game_state import game_state

        ascension = game_state.ascension
        self.base_block = 12 if ascension >= 9 else 9
        self.base_strength_gain = 4 if ascension >= 4 else 3

    def execute(self) -> None:
        """Gain strength and block."""
        from engine.game_state import game_state
        actions = []
        actions.append(
            ApplyPowerAction("strength", self.enemy, amount=self.base_strength_gain, source=self.enemy)
        )
        # Gain Block
        actions.append(GainBlockAction(self.base_block, self.enemy))
        from engine.game_state import game_state
        add_actions(actions)
class HyperBeam(Intention):
    """Deal heavy damage."""

    def __init__(self, enemy):
        super().__init__("Hyper Beam", enemy)
        from engine.game_state import game_state

        self.base_damage = 50 if game_state.ascension >= 4 else 45

    def execute(self) -> None:
        """Deal heavy damage to player."""
        from engine.game_state import game_state
        from engine.game_state import game_state
        add_actions([AttackAction(self.base_damage, game_state.player, self.enemy, "attack")])
class Stunned(Intention):
    """Does nothing (Stunned turn)."""

    def __init__(self, enemy):
        super().__init__("Stunned", enemy)

    def execute(self) -> None:
        """Do nothing."""
