from powers.base import Power
from powers.definitions.dexterity import DexterityPower
from utils.registry import register

@register("power")
class TemporaryDexterityPower(Power):
    name = "Temporary Dexterity"
    description = "Dexterity this turn."

    def on_turn_end(self):
        super().on_turn_end()
        if self.owner is not None:
            dexterity = self.owner.get_power("Dexterity")
            if dexterity is not None:
                dexterity.stack_amount(-self.amount)
            elif self.amount:
                self.owner.add_power(DexterityPower(amount=-self.amount))
            self.owner.remove_power(self)
