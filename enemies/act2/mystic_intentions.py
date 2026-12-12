"""Mystic specific intentions."""
from engine.runtime_api import add_action, add_actions

import random
from typing import List, TYPE_CHECKING

from enemies.intention import Intention

if TYPE_CHECKING:
    from enemies.base import Enemy
    from actions.base import Action


class AttackIntention(Intention):
    """Attack - Deals 8 damage, applies 2 Frail (9 dmg on A3+)."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("attack", enemy)
        from engine.game_state import game_state

        self.base_damage = 9 if game_state.ascension >= 2 else 8
        self.frail_stacks = 2
    
    def execute(self) -> None:
        """Execute Attack: deals damage and applies Frail."""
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


class BuffIntention(Intention):
    """Grant Strength to all living enemies."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("buff", enemy)
        from engine.game_state import game_state

        ascension = game_state.ascension
        self.base_strength_gain = 4 if ascension >= 17 else 3 if ascension >= 2 else 2
    
    def execute(self) -> None:
        """Execute Buff: all enemies gain Strength."""
        from actions.combat import ApplyPowerAction
        from engine.game_state import game_state
        
        actions = []
        
        # Buff all enemies
        if game_state and game_state.combat:
            for enemy in game_state.combat.enemies:
                if enemy.hp > 0:
                    actions.append(
                        ApplyPowerAction(
                            power="strength",
                            target=enemy,
                            amount=self.base_strength_gain,
                            duration=-1
                        )
                    )
        
        from engine.game_state import game_state
        
        add_actions(actions)
        
class HealIntention(Intention):
    """Heal all living enemies."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("heal", enemy)
        from engine.game_state import game_state

        self.base_heal = 20 if game_state.ascension >= 17 else 16
    
    def execute(self) -> None:
        """Execute Heal: all enemies heal."""
        from actions.combat import HealAction
        from engine.game_state import game_state
        
        actions = []
        
        # Heal all enemies
        if game_state and game_state.combat:
            for enemy in game_state.combat.enemies:
                if enemy.hp > 0:
                    actions.append(
                        HealAction(
                            amount=self.base_heal,
                            target=enemy
                        )
                    )
        
        from engine.game_state import game_state
        
        add_actions(actions)
        
