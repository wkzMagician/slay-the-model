"""Event: Ominous Forge - Event (All Acts)

A forge that allows upgrading a card or obtaining Warped Tongs with a curse.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import ChooseUpgradeCardAction, AddCardAction
from actions.reward import AddRelicAction
from localization import LocalStr
from utils.option import Option
from relics.global_relics.event import WarpedTongs
from cards.colorless import Pain


@register_event(category='special', event_id='ominous_forge', acts='shared', weight=100)
class OminousForge(Event):
    """Ominous Forge - upgrade card or get Warped Tongs + Pain."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.ominous_forge.description'
        ))
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.ominous_forge.forge'),
                detail=LocalStr('events.ominous_forge.forge_detail'),
                actions=[ChooseUpgradeCardAction(pile="deck")]
            ),
            Option(
                name=LocalStr('events.ominous_forge.rummage'),
                detail=LocalStr('events.ominous_forge.rummage_detail'),
                actions=[
                    AddRelicAction(relic=WarpedTongs()),
                    AddCardAction(card=Pain())
                ]
            ),
            Option(
                name=LocalStr('events.ominous_forge.leave'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.ominous_forge.title'),
            options=options
        ))
        
        self.end_event()
        from engine.game_state import game_state
        add_actions(actions)
