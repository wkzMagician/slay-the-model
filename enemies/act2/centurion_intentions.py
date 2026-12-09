"""Centurion specific intentions."""
from typing import TYPE_CHECKING

from engine.random_streams import get_rng
from engine.runtime_api import add_actions

from enemies.intention import Intention

if TYPE_CHECKING:
    from enemies.base import Enemy


class SlashIntention(Intention):
    """Slash - Deals 12 damage (14 on A3+)."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("slash", enemy)
        from engine.game_state import game_state

        self.base_damage = 14 if game_state.ascension >= 2 else 12
    
    def execute(self) -> None:
        """Execute Slash: deals damage to player."""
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


class ProtectIntention(Intention):
    """Give a random ally 15 Block (20 on A17+), or protect self if alone."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("protect", enemy)
        from engine.game_state import game_state

        self.base_block = 20 if game_state.ascension >= 17 else 15
    
    def execute(self) -> None:
        from actions.combat import GainBlockAction
        from engine.game_state import game_state

        combat = game_state.current_combat
        allies = [
            enemy for enemy in combat.enemies
            if enemy is not self.enemy and enemy.is_alive
            and (enemy.current_intention is None or enemy.current_intention.name != "escape")
        ] if combat is not None else []
        target = get_rng("ai").choice(allies) if allies else self.enemy
        add_actions([GainBlockAction(block=self.base_block, target=target)])


class FuryIntention(Intention):
    """Fury - Deals 6x3 damage (7x3 on A3+)."""
    
    def __init__(self, enemy: 'Enemy'):
        super().__init__("fury", enemy)
        from engine.game_state import game_state

        self.base_damage = 7 if game_state.ascension >= 2 else 6
        self.hits = 3
    
    def execute(self) -> None:
        """Execute Fury: deals 6x3 damage to player."""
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
