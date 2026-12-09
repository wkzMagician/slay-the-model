"""
Event 2 - The Cleric

[Heal] Lose 35 Gold. Heal 25% of your Max HP.
[Purify] Lose 50 (75 on A15+) Gold. Remove a card from your deck.
[Leave] Nothing happens.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from engine.card_pools import purgeable_deck_cards
from events.base_event import Event
from actions.card import ChooseRemoveCardAction
from actions.display import InputRequestAction, DisplayTextAction
from actions.reward import LoseGoldAction
from actions.combat import HealAction
from events.event_pool import register_event
from actions.base import LambdaAction
from localization import LocalStr
from utils.option import Option


@register_event(
    category="event",
    event_id="the_cleric",
    acts=[1],
    weight=100
)
class TheClericEvent(Event):
    """The Cleric - Heal or remove card for gold"""
    
    @classmethod
    def can_appear(cls) -> bool:
        from engine.game_state import game_state
        return game_state.player is not None and game_state.player.gold >= 35

    def trigger(self) -> None:
        """Trigger clerics encounter event"""
        from engine.game_state import game_state
        
        # Collect all actions
        actions = []

        # Display event description
        actions.append(DisplayTextAction(
            text_key="events.the_cleric.description"
        ))

        # Determine purify cost based on ascension
        purify_cost = 75 if game_state.ascension >= 15 else 50

        heal_amount = game_state.player.max_hp // 4
        can_purify = bool(purgeable_deck_cards(game_state.player, exclude_bottled=True))
        options = [
            Option(
                name=LocalStr("events.the_cleric.option1"),
                detail=LocalStr("events.the_cleric.heal_detail", cost=35, heal=heal_amount),
                enabled=game_state.player.gold >= 35,
                disabled_reason=LocalStr("events.require_gold", gold=35),
                actions=[LoseGoldAction(amount=35), HealAction(amount=heal_amount),
                         LambdaAction(self.end_event)],
            ),
            Option(
                name=LocalStr("events.the_cleric.option2"),
                detail=LocalStr("events.the_cleric.purify_detail", cost=purify_cost),
                enabled=can_purify and game_state.player.gold >= purify_cost,
                disabled_reason=(
                    LocalStr("events.require_gold", gold=purify_cost)
                    if can_purify else LocalStr("events.the_cleric.no_removal_targets")
                ),
                actions=[LoseGoldAction(amount=purify_cost),
                         ChooseRemoveCardAction(pile="deck", purgeable_only=True, exclude_bottled=True),
                         LambdaAction(self.end_event)],
            ),
            Option(name=LocalStr("events.the_cleric.option3"),
                   detail=LocalStr("events.no_effect"), actions=[LambdaAction(self.end_event)]),
        ]

        # Display options and wait for selection
        actions.append(InputRequestAction(
            title=LocalStr("events.the_cleric.title"),
            options=options
        ))

        add_actions(actions)
