"""Each bomb tracks its own damage and number of turns to detonation."""
from actions.combat_damage import DamageAllEnemiesAction
from powers.base import Power, StackType
from utils.combat import living_enemies
from utils.registry import register


@register("power")
class TheBombPower(Power):
    name = "The Bomb"
    description = "Deal damage to all enemies after N turns."
    stack_type = StackType.MULTI_INSTANCE
    is_buff = True

    def __init__(self, amount: int = 40, duration: int = 3, owner=None):
        super().__init__(amount=amount, duration=duration, owner=owner)
        self.damage = amount

    def on_turn_end(self):
        # Read old saved instances before their linked countdown updates _amount.
        damage = getattr(self, "damage", self._amount)
        if living_enemies() and self.tick():
            return [DamageAllEnemiesAction(damage)]
