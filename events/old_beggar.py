"""Event: Old Beggar - Act 2 Event

Pay gold to remove a card.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import ChooseRemoveCardAction
from actions.reward import LoseGoldAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state


@register_event(category='event', event_id='old_beggar', acts=[2], weight=100)
class OldBeggar(Event):
    """Old Beggar - pay gold to remove card."""
    
    @classmethod
    def can_appear(cls) -> bool:
        """Only appears if player has 75+ gold."""
        return game_state.player.gold >= 75
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.old_beggar.description'
        ))
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.old_beggar.offer_gold'),
                disabled_reason=LocalStr('events.require_gold', gold=75),
                detail=LocalStr('events.old_beggar.offer_gold_detail'),
                actions=[
                    LoseGoldAction(amount=75),
                    ChooseRemoveCardAction(pile="deck", purgeable_only=True, exclude_bottled=True)
                ],
                enabled=game_state.player.gold >= 75
            ),
            Option(
                name=LocalStr('events.old_beggar.leave'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.old_beggar.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
