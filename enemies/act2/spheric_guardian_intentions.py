"""Spheric Guardian specific intentions."""
from engine.runtime_api import add_action, add_actions

import random
from typing import List, TYPE_CHECKING

from enemies.intention import Intention

if TYPE_CHECKING:
    from enemies.base import Enemy
    from actions.base import Action


class ActivateIntention(Intention):
    """Activate - Gains 25 Block (35 on A17+)."""
    
    def __init__(self, enemy: 'Enemy', *, block: int):
        super().__init__("activate", enemy)
        self.base_block = block
    
    def execute(self) -> None:
        """Execute Activate: gains Block."""
        from actions.combat import GainBlockAction
        
        from engine.game_state import game_state
        add_actions(
        [
            GainBlockAction(
                block=self.base_block,
                target=self.enemy
            )
        ]
        )


class DebuffAttackIntention(Intention):
    """Attack and apply Frail."""
    
    def __init__(self, enemy: 'Enemy', *, damage: int):
        super().__init__("debuff_attack", enemy)
        self.base_damage = damage
        self.frail_stacks = 5
    
    def execute(self) -> None:
        """Execute Debuff Attack: deals damage and applies Frail."""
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


class SlamIntention(Intention):
    """Attack twice."""
    
    def __init__(self, enemy: 'Enemy', *, damage: int):
        super().__init__("slam", enemy)
        self.base_damage = damage
        self.hits = 2
    
    def execute(self) -> None:
        """Execute Slam: deals 10x2 damage to player."""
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


class HardenIntention(Intention):
    """Attack and gain 15 Block."""
    
    def __init__(self, enemy: 'Enemy', *, damage: int):
        super().__init__("harden", enemy)
        self.base_damage = damage
        self.base_block = 15
    
    def execute(self) -> None:
        """Execute Harden: deals damage and gains Block."""
        from actions.combat import AttackAction, GainBlockAction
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
            GainBlockAction(
                block=self.base_block,
                target=self.enemy
            )
        ]
        )
