"""Combust loses HP and damages all enemies at the end of the turn."""
from actions.combat_damage import DamageAllEnemiesAction, LoseHPAction
from engine.runtime_api import add_actions
from powers.base import Power, StackType
from utils.combat import living_enemies
from utils.registry import register


@register("power")
class CombustPower(Power):
    name = "Combust"
    description = "At end of turn, deal damage to all enemies."
    stack_type = StackType.INTENSITY
    is_buff = True

    def __init__(self, amount: int = 5, duration: int = -1, owner=None):
        super().__init__(amount=amount, duration=duration, owner=owner)
        self.hp_loss = 1

    def stack_amount(self, amount: int) -> None:
        super().stack_amount(amount)
        self.hp_loss = getattr(self, "hp_loss", 1) + 1

    def on_turn_end(self):
        super().on_turn_end()
        if self.owner is not None and living_enemies():
            add_actions([
                LoseHPAction(amount=getattr(self, "hp_loss", 1), target=self.owner, source=self.owner),
                DamageAllEnemiesAction(self.amount),
            ])
