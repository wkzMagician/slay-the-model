"""
Sadistic Nature power for combat effects.
Deal damage when applying debuff to enemy.
"""
from engine.runtime_api import add_action
from actions.combat import DealDamageAction
from powers.base import Power, StackType
from utils.registry import register
from utils.types import DamageType


@register("power")
class SadisticNaturePower(Power):
    """Deal damage when applying debuff to enemy."""

    name = "Sadistic Nature"
    description = "Deal damage when applying debuff to enemy."
    stack_type = StackType.INTENSITY
    is_buff = True

    def __init__(self, amount: int = 5, duration: int = -1, owner=None):
        """
        Args:
            amount: Damage amount (default 5, upgraded 7)
            duration: 0 for permanent (this combat)
        """
        super().__init__(amount=amount, duration=duration, owner=owner)

    def on_power_added(self, power, target=None, source=None):
        """Deal damage when a debuff is applied to an enemy by the player."""
        from enemies.base import Enemy
        from engine.game_state import game_state

        if self.owner is None or self.owner is not game_state.player or source is not self.owner:
            return
        if power.is_buff or not isinstance(target, Enemy):
            return

        add_action(DealDamageAction(
            damage=self.amount,
            target=target,
            source=self.owner,
            damage_type=DamageType.MAGICAL
        ))
