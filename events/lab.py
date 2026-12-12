"""Event: Lab - Shrine Event (All Acts)

A laboratory that provides free potions.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.base import LambdaAction
from actions.reward import OfferRandomPotionRewardsAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state


@register_event(category='special', event_id='lab', acts='shared', weight=100)
class Lab(Event):
    """Lab - obtain random potions."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.lab.description'
        ))
        
        # Ascension 15+ reduces potions from 3 to 2
        potion_count = 2 if game_state.ascension >= 15 else 3
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.lab.search'),
                detail=LocalStr('events.lab.search_detail', count=potion_count),
                actions=[
                    OfferRandomPotionRewardsAction(potion_count, character=game_state.player.character),
                    LambdaAction(self.end_event),
                ],
            ),
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.lab.title'),
            options=options
        ))
        
        add_actions(actions)
