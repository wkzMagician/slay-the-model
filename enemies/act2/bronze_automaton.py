"""Bronze Automaton boss enemy (Act 2)."""

from enemies.base import Enemy
from engine.random_streams import get_rng
from enemies.act2.bronze_automaton_intentions import (
    SpawnOrbs,
    Flail,
    Boost,
    HyperBeam,
    Stunned,
)
from utils.types import EnemyType


class BronzeAutomaton(Enemy):
    """Bronze Automaton is a boss found at the end of Act 2.

    Pattern:
    1. Spawn Orbs (start only)
    2. Flail
    3. Boost
    4. Flail
    5. Boost
    6. Hyper Beam
    7. Stunned
    Repeat 2-7

    On A19+: Stunned is replaced with Boost
    """

    enemy_type = EnemyType.BOSS
    select_intention_after_enemy_turn = True

    def __init__(self):
        from engine.game_state import game_state

        hp = self.get_hp_for_ascension(game_state.ascension)
        super().__init__(hp_range=(hp, hp))
        self.add_intention(SpawnOrbs(self))
        self.add_intention(Flail(self))
        self.add_intention(Boost(self))
        self.add_intention(HyperBeam(self))
        self.add_intention(Stunned(self))
        self._pattern_index = 0
        self._first_turn = True

    def on_combat_start(self, floor: int):
        """Initialize combat state and add Artifact 3."""
        self._pattern_index = 0
        self._first_turn = True
        # Add Artifact 3 at combat start
        from powers.definitions.artifact import ArtifactPower
        self.add_power(ArtifactPower(amount=3, owner=self))
        super().on_combat_start(floor)

    def determine_next_intention(self, floor: int):
        """Determine next intention based on fixed pattern.

        Pattern after Spawn Orbs:
        Flail -> Boost -> Flail -> Boost -> Hyper Beam -> Stunned -> repeat

        On A19+: Stunned is replaced with Boost
        """
        get_rng("ai").randint(0, 99)
        if self._first_turn:
            self._first_turn = False
            return self.intentions["Spawn Orbs"]  # First turn is always Spawn Orbs

        # Pattern: 0=Flail, 1=Boost, 2=Flail, 3=Boost, 4=Hyper Beam, 5=Stunned
        pattern = ["Flail", "Boost", "Flail", "Boost", "Hyper Beam", "Stunned"]
        
        # On A19+, replace Stunned with Boost
        from engine.game_state import game_state
        intention_name = pattern[self._pattern_index % 6]
        if game_state.ascension >= 19 and intention_name == "Stunned":
            intention_name = "Boost"
        
        self.current_intention = self.intentions[intention_name]
        self._pattern_index += 1

    def on_death(self) -> None:
        from actions.combat_damage import DefeatEnemyAction
        from enemies.act2.bronze_orb import BronzeOrb
        from engine.game_state import game_state
        from engine.runtime_api import add_actions

        super().on_death()
        combat = game_state.current_combat
        if combat is not None:
            add_actions([
                DefeatEnemyAction(enemy, source=self) for enemy in reversed(combat.enemies)
                if isinstance(enemy, BronzeOrb) and enemy.is_alive
            ], to_front=True)

    def get_hp_for_ascension(self, ascension: int) -> int:
        """Get HP based on ascension level.

        Base HP: 300
        A9+: 320
        """
        if ascension >= 9:
            return 320
        return 300
