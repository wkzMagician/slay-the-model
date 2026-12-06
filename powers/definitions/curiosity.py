"""
Curiosity power for enemies.
Gain Strength when the player plays a Power card.
"""
from actions.combat_status import ApplyPowerAction
from engine.runtime_api import add_action
from powers.base import Power, StackType
from powers.definitions.strength import StrengthPower
from utils.registry import register
from utils.types import CardType


@register("power")
class CuriosityPower(Power):
    """Enemy gains Strength whenever the player plays a Power card.
    
    Used by Awakened One boss.
    """
    
    name = "Curiosity"
    description = "Whenever the player plays a Power card, gain {amount} Strength."
    stack_type = StackType.INTENSITY
    is_buff = True
    observes_all_player_card_plays = True  # Beneficial effect for the enemy
    
    def __init__(self, amount: int = 1, duration: int = -1, owner=None):
        """
        Args:
            amount: Strength to gain per Power card played (default 1)
            duration: -1 for permanent
        """
        super().__init__(amount=amount, duration=duration, owner=owner)

    def on_card_play(self, card, targets) -> None:
        owner = self.owner
        if owner is not None and not owner.is_dead() and card.card_type == CardType.POWER:
            add_action(ApplyPowerAction(StrengthPower(amount=self.amount), target=owner, source=owner))
