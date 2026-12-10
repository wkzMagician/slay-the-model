from actions.combat import GainEnergyAction
from engine.runtime_api import add_action
from powers.base import Power, StackType
from utils.registry import register

@register("power")
class DevaPower(Power):
    name = "Deva"
    description = "At the start of your turn, gain Energy, then increase this by 1."
    stack_type = StackType.INTENSITY

    def __init__(self, amount: int = 1, duration: int = -1, owner=None):
        super().__init__(amount=amount, owner=owner)
        self.energy_gain = amount

    def stack_amount(self, amount: int) -> None:
        super().stack_amount(amount)
        self.energy_gain += 1

    def on_turn_start(self):
        if self.owner is not None and self.energy_gain > 0:
            add_action(GainEnergyAction(self.energy_gain))
            self.energy_gain += self.amount
