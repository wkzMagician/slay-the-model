from actions.combat import GainBlockAction
from engine.runtime_api import add_action
from powers.base import Power
from utils.registry import register
from utils.types import StatusType

@register("power")
class LikeWaterPower(Power):
    end_turn_before_cards = True
    name = "Like Water"
    description = "At the end of your turn, if you are in Calm, gain {amount} Block."

    def on_turn_end(self):
        super().on_turn_end()
        if self.owner is None:
            return
        if self.owner.status_manager.status == StatusType.CALM:
            add_action(GainBlockAction(self.amount, target=self.owner))
