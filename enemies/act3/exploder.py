"""Exploder enemy for Act 3."""
from engine.random_streams import get_rng

from enemies.act3.exploder_intentions import Attack, Explode
from enemies.base import Enemy
from utils.types import EnemyType


class Exploder(Enemy):
    """Exploder enemy - explodes after 2 attacks."""

    enemy_type = EnemyType.NORMAL
    select_intention_after_enemy_turn = True

    def __init__(self):
        from engine.game_state import game_state

        super().__init__(hp_range=(30, 35) if game_state.ascension >= 7 else (30, 30))
        self.add_intention(Attack(self))
        self.add_intention(Explode(self))
        self._turn_count = 0

    def on_combat_start(self, floor: int):
        """Reset turn count at combat start."""
        self._turn_count = 0
        super().on_combat_start(floor)

    def determine_next_intention(self, floor: int):
        """Determine next intention based on turn count.
        
        Pattern: Attack -> Attack -> Explode
        """
        get_rng("ai").randint(0, 99)
        self._turn_count += 1

        if self._turn_count <= 2:
            self.current_intention = self.intentions["Attack"]
        else:
            self.current_intention = self.intentions["Explode"]
