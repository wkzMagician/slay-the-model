from actions.combat_damage import DamageAllEnemiesAction
from engine.runtime_api import add_action
from powers.base import Power, StackType
from utils.registry import register

@register("power")
class OmegaPower(Power):
    name = "Omega"
    description = "At the end of your turn, deal {amount} damage to ALL enemies."
    stack_type = StackType.INTENSITY

    def on_turn_end(self):
        super().on_turn_end()
        add_action(DamageAllEnemiesAction(self.amount, source=self.owner))
