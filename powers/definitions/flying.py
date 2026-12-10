"""Flying power for Byrd-like aerial behavior."""
from powers.base import Power, StackType
from utils.damage_phase import DamagePhase
from utils.registry import register


@register("power")
class FlyingPower(Power):
    """Flying halves incoming damage and loses stacks when hit by attacks."""

    name = "Flying"
    modify_phase = DamagePhase.FINAL
    damage_priority = 50

    def __init__(self, amount: int = 1, duration: int = -1, owner=None):
        super().__init__(amount=amount, duration=duration, owner=owner)
        self.is_buff = True
        self.is_debuff = False
        self.stack_type = StackType.INTENSITY
        self.full_flight = amount

    def on_turn_start(self):
        if self.amount > 0:
            self.amount = getattr(self, "full_flight", getattr(self.owner, "flight_stacks", self.amount))

    def get_description(self) -> str:
        return (
            f"Take 50% less attack damage. "
            f"Lose 1 stack when hit ({self.amount} stack(s) left)."
        )

    def modify_damage_taken(self, base_damage: int) -> float:
        """Halve incoming attack damage while Flying has stacks."""
        if self.amount <= 0 or base_damage <= 0:
            return base_damage
        return base_damage * 0.5

    def on_physical_attack_taken(
        self,
        damage: int,
        source=None,
        card=None,
        damage_type: str = "physical",
    ):
        """Lose Flying on attack hit; ground and stun owner at 0 stacks."""
        if damage <= 0:
            return
        self.amount -= 1
        if self.amount > 0:
            return
        if self.owner is not None:
            self.owner.remove_power(self)
