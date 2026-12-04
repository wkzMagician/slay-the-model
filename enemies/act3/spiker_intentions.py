"""Spiker enemy intentions for Slay the Model."""
from engine.runtime_api import add_action, add_actions

import random
from typing import List

from actions.combat import AttackAction, ApplyPowerAction
from enemies.intention import Intention
class SpikeAttack(Intention):
    """Spiker Attack intention - deals damage."""
    
    def __init__(self, enemy):
        super().__init__("Attack", enemy)
        from engine.game_state import game_state

        self.base_damage = 9 if game_state.ascension >= 17 else 7
    
    def execute(self) -> None:
        """Execute Attack intention."""
        damage = self.base_damage
        from engine.game_state import game_state
        add_actions(
        [AttackAction(
            damage,
            game_state.player,
            self.enemy,
            "attack"
        )]
        )


class BuffThorns(Intention):
    """Spiker Buff Thorns intention - gains Thorns."""
    
    def __init__(self, enemy):
        super().__init__("Buff Thorns", enemy)
        self.base_amount = 2
    
    def execute(self) -> None:
        """Execute Buff Thorns intention."""
        add_action(ApplyPowerAction(
            power="thorns",
            target=self.enemy,
            amount=self.base_amount,
            duration=-1,
            source=self.enemy,
        ))
