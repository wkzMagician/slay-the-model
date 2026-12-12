"""Event: Shining Light - Act 1 Event.

Lose HP to upgrade up to two random cards.
"""
from engine.runtime_api import add_actions

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import UpgradeRandomCardAction
from actions.combat import DealDamageAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from utils.compatible_random import float32, java_round_float
from utils.types import DamageType


@register_event(category='event', event_id='shining_light', acts=[1], weight=100)
class ShiningLight(Event):
    """Shining Light - upgrade cards for HP."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.shining_light.description'
        ))
        
        # HP cost: 20% on normal, 30% on A15+
        hp_percent = 0.30 if game_state.ascension >= 15 else 0.20
        hp_loss = java_round_float(game_state.player.max_hp * float32(hp_percent))
        upgrade_count = min(2, sum(card.can_upgrade() for card in game_state.player.deck))
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.shining_light.enter'),
                detail=LocalStr(
                    'events.shining_light.enter_detail',
                    hp=hp_loss,
                    count=upgrade_count,
                ),
                enabled=upgrade_count > 0,
                disabled_reason=LocalStr('events.shining_light.no_upgradable_cards'),
                actions=[
                    DealDamageAction(
                        hp_loss, target=game_state.player, source=game_state.player,
                        damage_type=DamageType.PHYSICAL, damage_is_calculated=True,
                    ),
                    UpgradeRandomCardAction(count=2, selection_kind="shuffle"),
                ]
            ),
            Option(
                name=LocalStr('events.shining_light.leave'),
                detail=LocalStr('events.no_effect'),
                actions=[]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.shining_light.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
