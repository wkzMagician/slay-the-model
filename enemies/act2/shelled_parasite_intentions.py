"""Shelled Parasite specific intentions."""
from engine.runtime_api import add_action, add_actions

import random
from typing import List, TYPE_CHECKING

from enemies.intention import Intention

if TYPE_CHECKING:
    from enemies.base import Enemy
    from actions.base import Action


class DoubleStrikeIntention(Intention):
    """Attack twice."""
    
    def __init__(self, enemy: 'Enemy', *, damage: int):
        super().__init__("double_strike", enemy)
        self.base_damage = damage
        self.hits = 2
    
    def execute(self) -> None:
        """Execute Double Strike: deals 6x2 damage to player."""
        from actions.combat import AttackAction
        from engine.game_state import game_state
        
        if not game_state or not game_state.player:
            return
        actions = []
        for _ in range(self.hits):
            actions.append(
                AttackAction(
                    damage=self.base_damage,
                    target=game_state.player,
                    source=self.enemy,
                    damage_type="attack",
                )
            )
        from engine.game_state import game_state
        add_actions(actions)


class LifeSuckIntention(Intention):
    """Attack and heal for unblocked damage."""
    
    def __init__(self, enemy: 'Enemy', *, damage: int):
        super().__init__("life_suck", enemy)
        self.base_damage = damage
    
    def execute(self) -> None:
        """Execute Life Suck: deals damage, healing handled by on_damage_dealt callback."""
        from actions.combat import AttackAction
        from engine.game_state import game_state
        
        if not game_state or not game_state.player:
            return
        # Set flag so on_damage_dealt will create HealAction
        self.enemy.pending_life_suck_heal = True
        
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


class FeltIntention(Intention):
    """Attack and apply Frail."""
    
    def __init__(self, enemy: 'Enemy', *, damage: int):
        super().__init__("felt", enemy)
        self.base_damage = damage
        self.frail_stacks = 2
    
    def execute(self) -> None:
        """Execute Felt: deals damage and applies Frail."""
        from actions.combat import AttackAction, ApplyPowerAction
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
            ),
            ApplyPowerAction(
                power="frail",
                target=game_state.player,
                amount=self.frail_stacks,
                source=self.enemy,
            )
        ]
        )


class StunnedIntention(Intention):
    """Stunned - Does nothing."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("stunned", enemy)
    
    def execute(self) -> None:
        """Execute Stunned: does nothing."""
