"""Exploder enemy intentions for Act 3."""
from actions.combat import AttackAction, RollEnemyIntentionAction
from actions.combat_damage import DealDamageAction, DefeatEnemyAction
from engine.runtime_api import add_actions
from enemies.intention import Intention
from utils.types import DamageType


class Attack(Intention):
    """Attack intention for Exploder - deals damage."""

    def __init__(self, enemy):
        super().__init__("Attack", enemy)
        from engine.game_state import game_state

        self.base_damage = 11 if game_state.ascension >= 2 else 9

    def execute(self) -> None:
        """Execute attack action."""
        from engine.game_state import game_state
        add_actions([AttackAction(
            damage=self.base_damage,
            target=game_state.player,
            source=self.enemy,
            damage_type="attack"
        )])


class Explode(Intention):
    """Explode intention - deals heavy damage and dies."""

    def __init__(self, enemy):
        super().__init__("Explode", enemy)
        self.base_damage = 30

    def execute(self) -> None:
        """Execute explode action - deals damage and enemy dies."""
        from engine.game_state import game_state
        
        # The turn queues a roll before the explosive power resolves.
        add_actions([
            RollEnemyIntentionAction(self.enemy),
            DefeatEnemyAction(self.enemy, source=self.enemy),
            DealDamageAction(
                damage=self.base_damage,
                target=game_state.player,
                source=self.enemy,
                damage_type=DamageType.THORNS,
            ),
        ])
