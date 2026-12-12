"""Time Warp power for Time Eater boss.

Whenever the player plays a certain number of cards (x12), 
ends their turn and all enemies gain 2 Strength.
"""
from engine.runtime_api import add_actions
from actions.combat import ApplyPowerAction, EndTurnAction
from powers.base import Power, StackType
from utils.combat import living_enemies
from utils.registry import register
from tui.print_utils import tui_print
from localization import LocalStr


@register("power")
class TimeWarpPower(Power):
    """Time Warp - Time Eater's signature power.
    
    Whenever the player plays 12 cards, ends their turn 
    and all enemies gain 2 Strength.
    """
    
    name = "Time Warp"
    description = "Whenever you play 12 cards, end your turn and all enemies gain 2 Strength."
    stack_type = StackType.INTENSITY
    observes_all_player_card_plays = True
    is_buff = True
    localization_prefix = "powers"
    localizable_fields = ("name", "description")
    
    # Card threshold to trigger effect
    CARD_THRESHOLD = 12
    
    def __init__(self, amount: int = 0, duration: int = -1, owner=None):
        """
        Args:
            amount: Current card counter (starts at 0)
            duration: Always permanent (-1)
            owner: The enemy that has this power (Time Eater)
        """
        super().__init__(amount=amount, duration=duration, owner=owner)
        self.card_counter = amount  # Cards played since last trigger
    
    def on_card_play(self, card, targets):
        """Called when a card is played.
        
        Increments counter and triggers effect when threshold is reached.
        
        Args:
            card: The card that was played
            player: The player who played the card
            entities: List of enemies in combat
            
        Returns:
            List of actions to execute (EndTurn + GainStrength when triggered)
        """
        from localization import t
        
        self.card_counter += 1
        
        # Print counter progress
        tui_print(
            t(
                "powers.TimeWarpPower.counter",
                default=f"Time Warp: {self.card_counter}/{self.CARD_THRESHOLD}",
                counter=self.card_counter,
                threshold=self.CARD_THRESHOLD,
            )
        )
        
        if self.card_counter >= self.CARD_THRESHOLD:
            # Reset counter
            self.card_counter = 0
            
            # Print trigger message
            tui_print(
                t(
                    "powers.TimeWarpPower.trigger",
                    default="Time Warp triggers! Turn ended and all enemies gain Strength!",
                )
            )
            
            from powers.definitions.strength import StrengthPower

            add_actions([
                EndTurnAction(),
                *(ApplyPowerAction(StrengthPower(amount=2), enemy, source=enemy)
                  for enemy in living_enemies()),
            ])
        return
    @property
    def counter(self) -> int:
        """Current card counter."""
        return self.card_counter
    
    def info(self) -> str:
        """Get power info string."""
        return f"{self.local('name')} ({self.card_counter}/{self.CARD_THRESHOLD})"
