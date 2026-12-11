"""Event: Golden Shrine - Shrine Event (All Acts)

A shrine that offers gold or gold with a curse.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.reward import AddGoldAction
from actions.card import AddCardAction
from localization import LocalStr
from utils.option import Option
from cards.colorless import Regret
from engine.game_state import game_state


@register_event(category='shrine', event_id='golden_shrine', acts='shared', weight=100)
class GoldenShrine(Event):
    """Golden shrine - gain gold or gold with curse."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.golden_shrine.description'
        ))
        
        prayer_gold = 50 if game_state.ascension >= 15 else 100
        options = [
            Option(
                name=LocalStr('events.golden_shrine.pray'),
                detail=LocalStr('events.gain_gold', gold=prayer_gold),
                actions=[AddGoldAction(amount=prayer_gold)]
            ),
            Option(
                name=LocalStr('events.golden_shrine.desecrate'),
                detail=LocalStr('events.golden_shrine.desecrate_detail', gold=275),
                actions=[
                    AddGoldAction(amount=275),
                    AddCardAction(card=Regret())
                ]
            ),
            Option(
                name=LocalStr('events.golden_shrine.leave'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.golden_shrine.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
