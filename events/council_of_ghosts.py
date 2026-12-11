"""Event: Council of Ghosts - Act 2 Event

Trade 50% Max HP for 5 Apparition cards (3 on A15+).
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import AddCardAction
from actions.combat import LoseMaxHPAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from cards.colorless import Apparition


@register_event(category='event', event_id='council_of_ghosts', acts=[2], weight=100)
class CouncilOfGhosts(Event):
    """Council of Ghosts - Max HP for Apparition cards."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.council_of_ghosts.description'
        ))
        
        # Number of apparitions: 5 normal, 3 on A15+
        apparition_count = 3 if game_state.ascension >= 15 else 5
        max_hp = game_state.player.max_hp
        hp_loss = min(max_hp - 1, (max_hp + 1) // 2)
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.council_of_ghosts.accept'),
                detail=LocalStr('events.council_of_ghosts.accept_detail', hp=hp_loss, count=apparition_count),
                actions=[
                    # Lose 50% of Max HP
                    LoseMaxHPAction(amount=hp_loss),
                    *[AddCardAction(card=Apparition()) for _ in range(apparition_count)]
                ]
            ),
            Option(
                name=LocalStr('events.council_of_ghosts.refuse'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.council_of_ghosts.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
