"""Deca Boss intentions for Act 3."""
from engine.runtime_api import add_actions

from actions.base import LambdaAction
from actions.combat import (
    AttackAction,
    GainBlockAction,
    ApplyPowerAction,
)
from actions.card import AddCardAction
from enemies.intention import Intention
from cards.colorless.dazed import Dazed


class DecaBeam(Intention):
    """Deals 10x2 damage. Adds 2 Dazed into your discard pile."""
    
    def __init__(self, enemy):
        super().__init__("Beam", enemy)
        from engine.game_state import game_state

        ascension = getattr(game_state, "ascension", 0)
        self.base_damage = 12 if ascension >= 4 else 10
        self.base_hits = 2
    
    def execute(self) -> None:
        """Execute the intention."""
        from engine.game_state import game_state
        
        actions = []
        for _ in range(self.base_hits):
            actions.append(AttackAction(
                damage=self.base_damage,
                target=game_state.player,
                source=self.enemy,
                damage_type="attack"
            ))
        
        add_actions([*actions, LambdaAction(self._add_dazed)])

    @staticmethod
    def _add_dazed() -> None:
        from engine.game_state import game_state

        if not game_state.player.is_dead():
            add_actions([
                AddCardAction(Dazed(), "discard_pile", source="enemy"),
                AddCardAction(Dazed(), "discard_pile", source="enemy"),
            ], to_front=True)
        
class SquareOfProtection(Intention):
    """All enemies gain 16 Block. Gain 3 Plated Armor on A19+."""
    
    def __init__(self, enemy):
        super().__init__("Square of Protection", enemy)
        self.base_block = 16
    
    def execute(self) -> None:
        """Execute the intention - give all enemies block."""
        from engine.game_state import game_state
        
        actions = []
        combat = game_state.current_combat
        if combat is None:
            return
        for enemy in combat.enemies:
            if enemy.is_dead():
                continue
            actions.append(GainBlockAction(block=self.base_block, target=enemy))
            if self.enemy._add_plated_armor:
                actions.append(ApplyPowerAction(
                    power="PlatedArmor",
                    target=enemy,
                    amount=3,
                ))

        add_actions(actions)
        
