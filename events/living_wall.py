"""Event: Living Wall - Act 1 Event

A forced choice event where you must either remove, transform, or upgrade a card.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from engine.card_pools import purgeable_deck_cards
from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import ChooseRemoveCardAction, ChooseTransformCardAction, ChooseUpgradeCardAction
from localization import LocalStr
from utils.option import Option


@register_event(category='event', event_id='living_wall', acts=[1], weight=100)
class LivingWall(Event):
    """Living Wall - forced choice of remove/transform/upgrade card."""
    
    def trigger(self) -> None:
        from engine.game_state import game_state

        player = game_state.player
        can_remove = bool(purgeable_deck_cards(player, exclude_bottled=True))
        can_upgrade = any(card.can_upgrade() for card in player.deck)
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.living_wall.description'
        ))
        
        # Build options (must choose one)
        options = [
            Option(
                name=LocalStr('events.living_wall.forget'),
                detail=LocalStr('events.living_wall.forget_detail'),
                enabled=can_remove,
                actions=[ChooseRemoveCardAction(pile="deck", purgeable_only=True, exclude_bottled=True)]
            ),
            Option(
                name=LocalStr('events.living_wall.change'),
                detail=LocalStr('events.living_wall.change_detail'),
                enabled=can_remove,
                actions=[ChooseTransformCardAction(pile="deck", purgeable_only=True, exclude_bottled=True)]
            ),
            Option(
                name=LocalStr('events.living_wall.grow'),
                detail=LocalStr('events.living_wall.grow_detail'),
                enabled=can_upgrade,
                actions=[ChooseUpgradeCardAction(pile="deck")]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.living_wall.title'),
            options=options,
            must_select=can_remove or can_upgrade,
        ))
        
        self.end_event()
        add_actions(actions)
