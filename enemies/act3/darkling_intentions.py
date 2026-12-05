"""Darkling enemy intentions for Slay the Model."""
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions

from actions.base import Action
from actions.combat import AttackAction, ApplyPowerAction, GainBlockAction
from enemies.intention import Intention


class Harden(Intention):
    """Gain Block and, from Ascension 17, Strength."""

    def __init__(self, enemy):
        from engine.game_state import game_state

        super().__init__("Harden", enemy)
        self.base_block = 12
        self.base_strength_gain = 2 if game_state.ascension >= 17 else 0

    def local(self, field: str, **kwargs):
        if field == "description" and self.base_strength_gain:
            field = "description_strength"
        return super().local(field, **kwargs)

    def execute(self) -> None:
        actions: list[Action] = [GainBlockAction(self.base_block, self.enemy)]
        if self.base_strength_gain:
            actions.append(ApplyPowerAction(
                "strength", self.enemy, amount=self.base_strength_gain, source=self.enemy
            ))
        add_actions(actions)


class Nip(Intention):
    """Darkling Nip intention - deals damage."""

    def __init__(self, enemy):
        super().__init__("Nip", enemy)
        self._roll_damage()

    def _roll_damage(self):
        """Roll damage once during construction, after HP."""
        from engine.game_state import game_state

        if game_state.ascension >= 2:
            self.base_damage = get_rng("monster_hp").randint(9, 13)
        else:
            self.base_damage = get_rng("monster_hp").randint(7, 11)

    def execute(self) -> None:
        """Execute Nip intention."""
        from engine.game_state import game_state
        from engine.game_state import game_state
        add_actions(
        [AttackAction(
            self.base_damage,
            game_state.player,
            self.enemy,
            "attack"
        )]
        )


class Chomp(Intention):
    """Darkling Chomp intention - deals 8x2 damage."""

    def __init__(self, enemy):
        super().__init__("Chomp", enemy)
        from engine.game_state import game_state

        self.base_damage = 9 if game_state.ascension >= 2 else 8
        self.hit_count = 2

    def execute(self) -> None:
        """Execute Chomp intention."""
        from engine.game_state import game_state
        actions = []
        for _ in range(self._get_hits()):
            actions.append(AttackAction(
                self.base_damage,
                game_state.player,
                self.enemy,
                "attack"
            ))
        from engine.game_state import game_state
        add_actions(actions)
class Regrowing(Intention):
    """Darkling Regrowing intention - does nothing."""

    def __init__(self, enemy):
        super().__init__("Regrowing...", enemy)

    def execute(self) -> None:
        """Execute Regrowing intention - do nothing."""
class Reincarnate(Intention):
    """Darkling Reincarnate intention - revive with 50% HP."""

    def __init__(self, enemy):
        super().__init__("Reincarnate", enemy)

    def execute(self) -> None:
        """Execute Reincarnate intention."""
        from actions.combat import notify_enemy_spawned
        from powers.definitions.life_link import LifeLinkPower

        self.enemy.hp = self.enemy.max_hp // 2
        self.enemy._is_regrowing = False
        self.enemy.add_power(LifeLinkPower(owner=self.enemy))
        notify_enemy_spawned(self.enemy)
