from actions.card import AddCardAction
from engine.runtime_api import add_actions
from powers.base import Power, StackType
from utils.registry import register

@register("power")
class BattleHymnPower(Power):
    name = "Battle Hymn"
    description = "At the start of your turn, add a Smite into your hand."
    stack_type = StackType.INTENSITY

    def on_turn_start(self):
        from cards.colorless.smite import Smite

        add_actions([AddCardAction(Smite(), dest_pile="hand") for _ in range(self.amount)])
