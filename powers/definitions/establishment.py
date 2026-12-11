from powers.base import Power
from utils.registry import register

@register("power")
class EstablishmentPower(Power):
    name = "Establishment"
    description = "At the end of your turn, reduce the cost of retained cards by 1."

    def on_turn_end(self):
        super().on_turn_end()
        if self.owner is None:
            return
        for card in list(self.owner.card_manager.get_pile("hand")):
            if not card.ethereal and (card.retain or card.retain_this_turn) and card._cost >= 0:
                card.cost = max(0, card._cost - self.amount)
