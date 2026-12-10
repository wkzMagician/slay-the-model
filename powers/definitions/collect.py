from actions.card import AddCardAction
from actions.base import LambdaAction
from engine.runtime_api import add_actions
from powers.base import Power, StackType
from utils.registry import register

@register("power")
class CollectPower(Power):
    name = "Collect"
    description = "At the start of your turn, add Miracle+ to your hand."
    stack_type = StackType.DURATION

    def on_turn_end(self):
        return

    def on_turn_start(self):
        from cards.colorless.miracle import Miracle

        if self.owner is not None and self.duration > 0:
            miracle = Miracle()
            miracle.upgrade()
            add_actions([AddCardAction(miracle, dest_pile="hand"), LambdaAction(self._spend_turn)])

    def _spend_turn(self):
        if self.tick() and self.owner is not None:
            self.owner.remove_power(self)
