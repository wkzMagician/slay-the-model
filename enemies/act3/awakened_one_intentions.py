"""Awakened One Boss intentions for Act 3."""
from engine.runtime_api import add_action, add_actions

import random
from typing import List

from actions.combat import (
    AttackAction,
    GainBlockAction,
    ApplyPowerAction,
)
from actions.card import AddCardAction
from actions.base import LambdaAction
from cards.colorless.void import Void
from enemies.intention import Intention
from utils.types import PilePosType


class Slash(Intention):
    """Deals 20 damage."""
    
    def __init__(self, enemy):
        super().__init__("Slash", enemy)
        self.base_damage = 20
    
    def execute(self) -> None:
        """Execute the intention."""
        from engine.game_state import game_state
        from engine.game_state import game_state
        add_actions(
        [AttackAction(
            damage=self.base_damage,
            target=game_state.player,
            source=self.enemy,
            damage_type="attack"
        )]
        )


class SoulStrike(Intention):
    """Deals 6x4 damage."""
    
    def __init__(self, enemy):
        super().__init__("Soul Strike", enemy)
        self.base_damage = 6
        self.base_hits = 4
    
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
        from engine.game_state import game_state
        add_actions(actions)
class Rebirth(Intention):
    """Restore HP and enter phase two after the zero-HP cleanup."""
    
    def __init__(self, enemy):
        super().__init__("Rebirth", enemy)
    
    def execute(self) -> None:
        """Execute the intention."""
        # Heal to full HP
        self.enemy.heal(self.enemy.max_hp)
        # Switch to phase 2
        self.enemy._phase = 2
class DarkEcho(Intention):
    """Deals 40 damage."""
    
    def __init__(self, enemy):
        super().__init__("Dark Echo", enemy)
        self.base_damage = 40
    
    def execute(self) -> None:
        """Execute the intention."""
        from engine.game_state import game_state
        from engine.game_state import game_state
        add_actions(
        [AttackAction(
            damage=self.base_damage,
            target=game_state.player,
            source=self.enemy,
            damage_type="attack"
        )]
        )


class Sludge(Intention):
    """Deals 18 damage and inserts a Void into the draw pile."""
    
    def __init__(self, enemy):
        super().__init__("Sludge", enemy)
        self.base_damage = 18
    
    def execute(self) -> None:
        from engine.game_state import game_state

        add_actions([
            AttackAction(
                damage=self.base_damage,
                target=game_state.player,
                source=self.enemy,
                damage_type="attack",
            ),
            LambdaAction(self._add_void),
        ])

    @staticmethod
    def _add_void() -> None:
        from engine.game_state import game_state

        if not game_state.player.is_dead():
            add_action(AddCardAction(Void(), "draw_pile", source="enemy", position=PilePosType.RANDOM), to_front=True)


class Tackle(Intention):
    """Deals 10x3 damage."""
    
    def __init__(self, enemy):
        super().__init__("Tackle", enemy)
        self.base_damage = 10
        self.base_hits = 3
    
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
        from engine.game_state import game_state
        add_actions(actions)
