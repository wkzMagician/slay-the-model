"""Gremlin Nob elite enemy intentions."""
from engine.runtime_api import add_action, add_actions

from typing import List, TYPE_CHECKING

from enemies.intention import Intention

if TYPE_CHECKING:
    from enemies.base import Enemy
    from actions.base import Action


class BellowIntention(Intention):
    """Gain Enrage, which grants Strength when the player uses Skills."""
    
    def __init__(self, enemy: 'Enemy', amount: int = 2):
        super().__init__("bellow", enemy)
        self.base_amount = amount
    
    def execute(self) -> None:
        """Gain the Enrage shown in the intention."""
        from actions.combat import ApplyPowerAction

        add_action(ApplyPowerAction(
            power="Enrage",
            target=self.enemy,
            amount=self.base_amount,
            duration=-1,
        ))


class SkullBashIntention(Intention):
    """Skull Bash - Deals 6 damage (8 on A9+), applies 2 Vulnerable."""
    
    def __init__(self, enemy: 'Enemy', damage: int = 6):
        super().__init__("skull_bash", enemy)
        self.base_damage = damage
        self.vulnerable_stacks = 2
    
    def execute(self) -> None:
        """Execute Skull Bash: deal damage and apply Vulnerable."""
        from actions.combat import AttackAction, ApplyPowerAction
        from engine.game_state import game_state
        
        actions = []
        
        if game_state and game_state.player:
            # Deal damage
            actions.append(
                AttackAction(
                    damage=self.base_damage,
                    target=game_state.player,
                    source=self.enemy,
                    damage_type="attack",
                )
            )
            # Apply Vulnerable
            from powers.definitions.vulnerable import VulnerablePower
            actions.append(
                ApplyPowerAction(
                    VulnerablePower(amount=self.vulnerable_stacks, duration=self.vulnerable_stacks, owner=game_state.player),
                    game_state.player,
                    source=self.enemy,
                )
            )
        
        from engine.game_state import game_state
        
        add_actions(actions)
        
class BullRushIntention(Intention):
    """Bull Rush - Deals 14 damage (18 on A9+)."""
    
    def __init__(self, enemy: 'Enemy', damage: int = 14):
        super().__init__("bull_rush", enemy)
        self.base_damage = damage
    
    def execute(self) -> None:
        """Execute Bull Rush: deal damage."""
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
