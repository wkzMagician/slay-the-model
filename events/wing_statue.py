"""Event: Wing Statue - Act 1 Event

Remove a card for HP or gain gold with a high-damage attack.
"""
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions

from events.base_event import Event
from events.event_pool import register_event
from actions.base import LambdaAction
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import ChooseRemoveCardAction
from actions.reward import AddGoldAction
from actions.combat import DealDamageAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from utils.types import CardType, DamageType


@register_event(category='event', event_id='wing_statue', acts=[1], weight=100)
class WingStatue(Event):
    """Wing Statue - remove card for HP or gold for attack."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.wing_statue.description'
        ))
        
        has_10_damage_attack = any(
            card.card_type == CardType.ATTACK and card.damage >= 10
            for card in game_state.player.deck
        )
        
        # Build options
        options = [
            Option(
                name=LocalStr('events.wing_statue.pray'),
                detail=LocalStr('events.wing_statue.pray_detail', hp=7),
                actions=[
                    DealDamageAction(
                        7, target=game_state.player, source=game_state.player,
                        damage_type=DamageType.PHYSICAL, damage_is_calculated=True,
                    ),
                    ChooseRemoveCardAction(pile="deck", purgeable_only=True, exclude_bottled=True)
                ]
            )
        ]
        
        options.append(Option(
            name=LocalStr('events.wing_statue.destroy'),
            detail=LocalStr('events.wing_statue.destroy_detail'),
            enabled=has_10_damage_attack,
            disabled_reason=LocalStr('events.wing_statue.require_attack', damage=10),
            actions=[LambdaAction(self._destroy)],
        ))

        options.append(Option(
            name=LocalStr('events.wing_statue.leave'),
            detail=LocalStr('events.no_effect'),
            actions=[]
        ))
        
        actions.append(InputRequestAction(
            title=LocalStr('events.wing_statue.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)

    def _destroy(self) -> None:
        gold = get_rng("misc").randint(50, 80)
        add_action(AddGoldAction(amount=gold), to_front=True)
