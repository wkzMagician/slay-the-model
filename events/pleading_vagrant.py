"""Event: Pleading Vagrant - Act 2 Event

Gold for relic or free relic with Shame curse.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import AddCardAction
from actions.reward import AddScreenlessRelicAction, LoseGoldAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from cards.colorless import Shame


@register_event(category='event', event_id='pleading_vagrant', acts=[2], weight=100)
class PleadingVagrant(Event):
    """Pleading Vagrant - gold for relic or free relic + curse."""

    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.pleading_vagrant.description'
        ))
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.pleading_vagrant.offer_gold'),
                disabled_reason=LocalStr('events.require_gold', gold=85),
                detail=LocalStr('events.pleading_vagrant.offer_gold_detail'),
                actions=[
                    LoseGoldAction(amount=85),
                    AddScreenlessRelicAction()
                ],
                enabled=game_state.player.gold >= 85
            ),
            Option(
                name=LocalStr('events.pleading_vagrant.rob'),
                detail=LocalStr('events.pleading_vagrant.rob_detail'),
                actions=[
                    AddScreenlessRelicAction(),
                    AddCardAction(card=Shame())
                ]
            ),
            Option(
                name=LocalStr('events.pleading_vagrant.leave'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.pleading_vagrant.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
