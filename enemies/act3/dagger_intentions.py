"""Dagger minion intentions for Slay the Model."""
from actions.base import LambdaAction
from actions.card import AddCardAction
from actions.combat import AttackAction, RemoveEnemyAction
from enemies.intention import Intention
from engine.runtime_api import add_actions


class WoundIntention(Intention):
    """Dagger Wound intention - deals damage and adds Wound."""
    
    def __init__(self, enemy):
        super().__init__("Wound", enemy)
        self.base_damage = 9
    
    def execute(self) -> None:
        """Execute Wound intention."""
        from engine.game_state import game_state
        
        add_actions([
            AttackAction(self.base_damage, game_state.player, self.enemy, "attack"),
            LambdaAction(self._add_wound),
        ])

    @staticmethod
    def _add_wound() -> None:
        from cards.colorless import Wound
        from engine.game_state import game_state

        if not game_state.player.is_dead():
            AddCardAction(Wound(), "discard_pile", source="enemy").execute()


class ExplodeIntention(Intention):
    """Dagger Explode intention - deals damage and dies."""
    
    def __init__(self, enemy):
        super().__init__("Explode", enemy)
        self.base_damage = 25
    
    def execute(self) -> None:
        """Execute Explode intention."""
        from actions.combat import LoseHPAction, RollEnemyIntentionAction
        from engine.game_state import game_state

        add_actions([
            AttackAction(self.base_damage, game_state.player, self.enemy, "attack"),
            LoseHPAction(amount=self.enemy.hp, target=self.enemy, source=self.enemy),
            RemoveEnemyAction(self.enemy),
            RollEnemyIntentionAction(self.enemy),
        ])
