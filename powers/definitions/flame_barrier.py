"""
Flame Barrier power for Ironclad.
Gain block, deal damage to enemies that attack.
"""
from engine.runtime_api import add_action
from engine.messages import DamageResolvedMessage
from engine.subscriptions import MessagePriority, subscribe
from powers.base import Power, StackType
from actions.combat import DealDamageAction, RemovePowerAction
from utils.registry import register
from utils.types import DamageType


@register("power")
class FlameBarrierPower(Power):
    """Gain block. Deal damage to enemies that attack you."""

    name = "Flame Barrier"
    description = "Deal damage to enemies that attack you."
    stack_type = StackType.INTENSITY
    is_buff = True

    def __init__(self, amount: int = 5, duration: int = 1, owner=None):
        """
        Args:
            amount: Not used
            duration: Duration in turns
        """
        super().__init__(amount=amount, duration=duration, owner=owner)

    def on_turn_end(self):
        return

    def on_turn_start(self):
        if self.owner is not None:
            add_action(RemovePowerAction(self.idstr, self.owner))

    @subscribe(DamageResolvedMessage, priority=MessagePriority.REACTION)
    def on_damage_resolved(self, result: DamageResolvedMessage):
        """Deal damage to attacker when this creature is attacked."""
        if (self.owner is not result.target or result.source is None
                or result.source is self.owner or result.damage_type != DamageType.PHYSICAL):
            return
        add_action(DealDamageAction(
            damage=self.amount,
            target=result.source,
            damage_type=DamageType.THORNS,
            source=self.owner,
        ), to_front=True)
