"""Event: Vampires - Act 2 Event

Trade Strikes for Bites at Max HP cost.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import AddCardAction, RemoveAllStrikesAction
from actions.reward import LoseRelicAction
from actions.combat import LoseMaxHPAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from cards.colorless.bite import Bite
from relics.global_relics.common import BloodVial


@register_event(category='event', event_id='vampires', acts=[2], weight=100)
class Vampires(Event):
    """Vampires - Strikes to Bites for Max HP."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.vampires.description'
        ))
        
        # Check if player has Blood Vial
        has_blood_vial = any(
            isinstance(r, BloodVial) for r in game_state.player.relics
        )
        
        # Build options
        options = []
        max_hp = game_state.player.max_hp
        hp_loss = min(max_hp - 1, (3 * max_hp + 9) // 10)
        
        if has_blood_vial:
            options.append(Option(
                name=LocalStr('events.vampires.offer_blood_vial'),
                detail=LocalStr('events.vampires.offer_blood_vial_detail'),
                actions=[
                    LoseRelicAction(relic_type=BloodVial),
                    RemoveAllStrikesAction(),
                    *[AddCardAction(card=Bite()) for _ in range(5)]
                ]
            ))
        
        options.extend([
            Option(
                name=LocalStr('events.vampires.accept'),
                detail=LocalStr('events.vampires.accept_detail', hp=hp_loss),
                actions=[
                    LoseMaxHPAction(amount=hp_loss),
                    RemoveAllStrikesAction(),
                    *[AddCardAction(card=Bite()) for _ in range(5)]
                ]
            ),
            Option(
                name=LocalStr('events.vampires.refuse'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ])
        
        actions.append(InputRequestAction(
            title=LocalStr('events.vampires.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
