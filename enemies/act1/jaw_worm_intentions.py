"""JawWorm specific intentions."""
from engine.runtime_api import add_action, add_actions

import random
from typing import List, TYPE_CHECKING

from enemies.intention import Intention

if TYPE_CHECKING:
    from enemies.base import Enemy
    from actions.base import Action
    from engine.game_state import GameState


class ChompIntention(Intention):
    """Chomp deals damage based on Ascension."""
    
    def __init__(self, enemy: 'Enemy'):
        from engine.game_state import game_state

        super().__init__("chomp", enemy)
        self.base_damage = 12 if game_state.ascension >= 2 else 11
    
    def execute(self) -> None:
        """Deal Chomp damage to the player."""
        from actions.combat import AttackAction
        from engine.game_state import game_state
        
        if not game_state or not game_state.player:
            return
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


class BellowIntention(Intention):
    """Bellow grants Strength and Block based on Ascension."""
    
    def __init__(self, enemy: 'Enemy'):
        from engine.game_state import game_state

        super().__init__("bellow", enemy)
        ascension = game_state.ascension
        self.base_strength_gain = 5 if ascension >= 17 else 4 if ascension >= 2 else 3
        self.base_block = 9 if ascension >= 17 else 6
    
    def execute(self) -> None:
        """Execute Bellow: gains 3 Strength and 6 Block."""
        from actions.combat import GainBlockAction, ApplyPowerAction
        
        from engine.game_state import game_state
        add_actions(
        [
            ApplyPowerAction(
                power="strength",
                target=self.enemy,
                amount=self.base_strength_gain,
                duration=-1
            ),
            GainBlockAction(
                block=self.base_block,
                target=self.enemy
            )
        ]
        )


class ThrashIntention(Intention):
    """Thrash - Deals 7 damage and gains 5 Block."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("thrash", enemy)
        self.base_damage = 7
        self.base_block = 5
    
    def execute(self) -> None:
        """Execute Thrash: deals 7 damage and gains 5 Block."""
        from actions.combat import AttackAction, GainBlockAction
        from engine.game_state import game_state
        
        if not game_state or not game_state.player:
            return
        base_damage = self.base_damage
        
        from engine.game_state import game_state
        add_actions(
        [
            AttackAction(
                damage=lambda: base_damage,
                target=game_state.player,
                source=self.enemy,
                damage_type="attack",
            ),
            GainBlockAction(
                block=self.base_block,
                target=self.enemy
            )
        ]
        )
