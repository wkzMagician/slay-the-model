"""Event: Augmenter - Act 2 Event

Exclusive source of J.A.X. card and Mutagenic Strength relic.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from engine.card_pools import purgeable_deck_cards
from events.base_event import Event, relic_or_circlet
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import AddCardAction, ChooseTransformCardAction
from actions.reward import AddRelicAction
from localization import LocalStr
from utils.option import Option
from cards.colorless import JAX
from relics.global_relics.event import MutagenicStrength


@register_event(category='event', event_id='augmenter', acts=[2], weight=100)
class Augmenter(Event):
    """Augmenter - exclusive cards and relic."""
    
    def trigger(self) -> None:
        from engine.game_state import game_state

        can_transform_two = len(purgeable_deck_cards(game_state.player)) >= 2
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.augmenter.description'
        ))
        
        mutagen_reward = relic_or_circlet(MutagenicStrength())
        # Build options
        options = [
            Option(
                name=LocalStr('events.augmenter.test_jax'),
                detail=LocalStr('events.augmenter.test_jax_detail'),
                actions=[AddCardAction(card=JAX())]
            ),
            Option(
                name=LocalStr('events.augmenter.transform'),
                detail=LocalStr('events.augmenter.transform_detail'),
                enabled=can_transform_two,
                disabled_reason=LocalStr("events.augmenter.not_enough_cards"),
                actions=[ChooseTransformCardAction(pile="deck", amount=2, purgeable_only=True)],
            ),
            Option(
                name=LocalStr('events.augmenter.mutagens'),
                detail=LocalStr('events.augmenter.mutagens_detail', relic=mutagen_reward.local("name")),
                actions=[AddRelicAction(relic=mutagen_reward)]
            )
        ]
        
        actions.append(InputRequestAction(
            title=LocalStr('events.augmenter.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
