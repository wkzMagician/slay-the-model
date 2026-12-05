"""Event: Winding Halls - Act 3 Event

Trade-offs for cards, healing, or a loss of maximum HP.
"""
from engine.runtime_api import add_actions

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import AddCardAction
from actions.combat import HealAction, LoseHPAction, LoseMaxHPAction
from localization import LocalStr
from utils.compatible_random import float32, java_round_float
from utils.option import Option
from engine.game_state import game_state
from cards.colorless.madness import Madness
from cards.colorless.writhe import Writhe


@register_event(category='event', event_id='winding_halls', acts=[3], weight=100)
class WindingHalls(Event):
    """Winding Halls - trade-offs for cards/heal."""

    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.winding_halls.description'
        ))
        
        # HP percentages: 12.5% normal, 18% on A15+
        hp_percent = 0.18 if game_state.ascension >= 15 else 0.125
        heal_percent = 0.20 if game_state.ascension >= 15 else 0.25
        max_hp = float32(game_state.player.max_hp)
        hp_loss = java_round_float(max_hp * float32(hp_percent))
        healing = java_round_float(max_hp * float32(heal_percent))
        max_hp_loss = java_round_float(max_hp * float32(0.05))
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.winding_halls.embrace_madness'),
                detail=LocalStr('events.winding_halls.embrace_madness_detail', hp=hp_loss),
                actions=[
                    LoseHPAction(amount=hp_loss),
                    AddCardAction(card=Madness()),
                    AddCardAction(card=Madness())
                ]
            ),
            Option(
                name=LocalStr('events.winding_halls.focus'),
                detail=LocalStr('events.winding_halls.focus_detail', heal=healing),
                actions=[
                    HealAction(amount=healing),
                    AddCardAction(card=Writhe())
                ]
            ),
            Option(
                name=LocalStr('events.winding_halls.retrace'),
                detail=LocalStr('events.winding_halls.retrace_detail', hp=max_hp_loss),
                actions=[LoseMaxHPAction(amount=max_hp_loss)]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.winding_halls.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
