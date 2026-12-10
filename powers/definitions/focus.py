"""Focus Power - Increases orb effectiveness for Defect."""
from powers.attribute import SignedAttributePower
from utils.registry import register


@register("power")
class FocusPower(SignedAttributePower):
    name = "Focus"
    description = "Your Orbs gain additional effectiveness equal to {amount}."

    def __init__(self, amount: int = 0, owner=None, duration: int = -1):
        super().__init__(amount=amount, owner=owner, duration=duration)
