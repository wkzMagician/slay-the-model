"""The three members of the Masked Bandits event encounter."""
from actions.combat import ApplyPowerAction, AttackAction, GainBlockAction
from enemies.base import Enemy
from enemies.intention import Intention
from engine.runtime_api import add_action, add_actions


class BanditAttack(Intention):
    def __init__(self, name, enemy, damage, *, hits=1):
        super().__init__(name, enemy)
        self.base_damage = damage
        self.hits = hits

    def execute(self):
        from engine.game_state import game_state

        add_actions([AttackAction(self.base_damage, game_state.player, self.enemy)
                     for _ in range(self.hits)])


class AgonizingSlash(BanditAttack):
    def __init__(self, enemy, damage, weak):
        super().__init__("agonizing_slash", enemy, damage)
        self.base_amount = weak

    def execute(self):
        from engine.game_state import game_state

        super().execute()
        add_action(ApplyPowerAction("Weak", game_state.player, amount=self.base_amount, source=self.enemy))


class MockIntention(Intention):
    def execute(self):
        """Romeo spends his opening turn taunting the player."""


class BearHug(Intention):
    def __init__(self, enemy, dexterity_loss):
        super().__init__("bear_hug", enemy)
        self.base_amount = dexterity_loss

    def execute(self):
        from engine.game_state import game_state

        add_action(ApplyPowerAction("Dexterity", game_state.player, amount=-self.base_amount, source=self.enemy))


class Lunge(BanditAttack):
    def __init__(self, enemy, damage):
        super().__init__("lunge", enemy, damage)
        self.base_block = 9

    def execute(self):
        super().execute()
        add_action(GainBlockAction(block=self.base_block, target=self.enemy))


class Pointy(Enemy):
    formation_position = -320
    roll_fixed_opening_intention = True
    select_intention_after_enemy_turn = True

    def __init__(self):
        from engine.game_state import game_state

        ascension = game_state.ascension
        hp = 34 if ascension >= 7 else 30
        super().__init__(hp_range=(hp, hp))
        self.add_intention(BanditAttack("double_stab", self, 6 if ascension >= 2 else 5, hits=2))

    def determine_next_intention(self, floor=1):
        return self.intentions["double_stab"]


class Romeo(Enemy):
    formation_position = -75
    roll_fixed_opening_intention = True
    select_intention_after_enemy_turn = True

    def __init__(self):
        from engine.game_state import game_state

        ascension = game_state.ascension
        super().__init__(hp_range=(37, 41) if ascension >= 7 else (35, 39))
        self.add_intention(MockIntention("mock", self))
        self.add_intention(AgonizingSlash(self, 12 if ascension >= 2 else 10, 3 if ascension >= 17 else 2))
        self.add_intention(BanditAttack("cross_slash", self, 17 if ascension >= 2 else 15))

    def determine_next_intention(self, floor=1):
        from engine.game_state import game_state

        history = self.history_intentions
        if not history:
            return self.intentions["mock"]
        if history[-1] == "agonizing_slash":
            return self.intentions["cross_slash"]
        if game_state.ascension >= 17 and history[-2:] == ["agonizing_slash", "cross_slash"]:
            return self.intentions["cross_slash"]
        return self.intentions["agonizing_slash"]


class Bear(Enemy):
    formation_position = 150
    roll_fixed_opening_intention = True
    select_intention_after_enemy_turn = True

    def __init__(self):
        from engine.game_state import game_state

        ascension = game_state.ascension
        super().__init__(hp_range=(40, 44) if ascension >= 7 else (38, 42))
        self.add_intention(BearHug(self, 4 if ascension >= 17 else 2))
        self.add_intention(Lunge(self, 10 if ascension >= 2 else 9))
        self.add_intention(BanditAttack("maul", self, 20 if ascension >= 2 else 18))

    def determine_next_intention(self, floor=1):
        if not self.history_intentions:
            return self.intentions["bear_hug"]
        if self.history_intentions[-1] == "lunge":
            return self.intentions["maul"]
        return self.intentions["lunge"]
