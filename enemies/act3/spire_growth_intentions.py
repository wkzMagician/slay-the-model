"""Spire Growth enemy intentions for Slay the Model."""
from engine.runtime_api import add_action, add_actions

from actions.combat import AttackAction, ApplyPowerAction
from enemies.intention import Intention


class Constrict(Intention):
    """Spire Growth Constrict intention - applies Constricted."""
    
    def __init__(self, enemy):
        from engine.game_state import game_state

        super().__init__("Constrict", enemy)
        self.base_amount = 12 if game_state.ascension >= 17 else 10
    
    def execute(self) -> None:
        """Execute Constrict intention."""
        from engine.game_state import game_state
        from powers.definitions.constricted import ConstrictedPower

        add_action(ApplyPowerAction(
            ConstrictedPower(amount=self.base_amount, source=self.enemy),
            game_state.player, source=self.enemy,
        ))


class QuickTackle(Intention):
    """Spire Growth Quick Tackle intention - deals damage."""
    
    def __init__(self, enemy):
        super().__init__("Quick Tackle", enemy)
        from engine.game_state import game_state

        self.base_damage = 18 if game_state.ascension >= 17 else 16
    
    def execute(self) -> None:
        """Execute Quick Tackle intention."""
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


class Smash(Intention):
    """Spire Growth Smash intention - deals damage."""
    
    def __init__(self, enemy):
        super().__init__("Smash", enemy)
        from engine.game_state import game_state

        self.base_damage = 25 if game_state.ascension >= 17 else 22
    
    def execute(self) -> None:
        """Execute Smash intention."""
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
