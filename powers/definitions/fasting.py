from powers.base import Power
from utils.registry import register

@register("power")
class FastingPower(Power):
    name = "Fasting"
    description = "Gain 1 less Energy at the start of each turn."
    is_buff = False

    def on_turn_start(self):
        if self.owner is not None:
            self.owner.gain_energy(-self.amount)
