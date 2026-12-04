"""Repulsor enemy intentions for Slay the Model."""
from actions.card import AddCardAction
from actions.combat import AttackAction
from enemies.intention import Intention
from engine.runtime_api import add_actions
from utils.types import PilePosType


class DazeIntention(Intention):
    """Repulsor Daze intention - adds Dazed cards to player's draw pile."""
    
    def __init__(self, enemy):
        super().__init__("Daze", enemy)
        self.base_amount = 2
    
    def execute(self) -> None:
        """Execute Daze intention - adds 2 Dazed cards to draw pile."""
        from cards.colorless import Dazed
        
        add_actions([
            AddCardAction(Dazed(), dest_pile="draw_pile", source="enemy", position=PilePosType.RANDOM)
            for _ in range(self.base_amount)
        ])
        
class RepulsorAttack(Intention):
    """Repulsor Attack intention - deals damage."""
    
    def __init__(self, enemy):
        super().__init__("Attack", enemy)
        from engine.game_state import game_state

        self.base_damage = 13 if game_state.ascension >= 17 else 11
    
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
