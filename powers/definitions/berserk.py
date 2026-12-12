"""Berserk power grants Energy at the start of the turn."""
from powers.base import Power, StackType
from utils.registry import register


@register("power")
class BerserkPower(Power):
    """At the start of your turn, gain Energy."""
    
    name = "Berserk"
    description = "At the start of your turn, gain Energy."
    stack_type = StackType.INTENSITY
    
    def __init__(self, amount: int = 1, duration: int = -1, owner=None):
        super().__init__(amount=amount, duration=duration, owner=owner)
    
    def on_turn_start(self):
        """Gain Energy at start of turn."""
        
        # Gain 1 Energy directly
        if self.owner and hasattr(self.owner, 'gain_energy'):
            self.owner.gain_energy(self.amount)
        
        return
