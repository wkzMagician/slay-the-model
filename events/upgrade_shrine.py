"""Event: Upgrade Shrine - Shrine Event (All Acts)

A shrine that allows upgrading a card.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import ChooseUpgradeCardAction
from localization import LocalStr
from utils.option import Option


@register_event(category='shrine', event_id='upgrade_shrine', acts='shared', weight=100)
class UpgradeShrine(Event):
    """Upgrade shrine - upgrade a card."""
    
    def trigger(self) -> None:
        from engine.game_state import game_state

        has_upgradable_cards = any(card.can_upgrade() for card in game_state.player.deck)
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.upgrade_shrine.description'
        ))
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.upgrade_shrine.pray'),
                detail=LocalStr('events.upgrade_shrine.pray_detail'),
                actions=[ChooseUpgradeCardAction(pile="deck", amount=1)],
                enabled=has_upgradable_cards,
                disabled_reason=LocalStr('events.upgrade_shrine.no_upgradable_cards'),
            ),
            Option(
                name=LocalStr('events.upgrade_shrine.leave'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.upgrade_shrine.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
