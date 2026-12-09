"""Sensory Stone grants independent colorless rewards for remembered events."""
from typing import TYPE_CHECKING

from actions.base import Action, LambdaAction
from actions.card_choice import card_reward_options
from actions.combat import LoseHPAction
from actions.display import DisplayTextAction, InputRequestAction
from engine.card_rewards import colorless_reward_cards
from engine.game_state import game_state
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions
from events.base_event import Event
from events.event_pool import register_event
from localization import LocalStr
from utils.option import Option

if TYPE_CHECKING:
    from cards.base import Card


@register_event(category="event", event_id="sensory_stone", acts=[3], weight=100)
class SensoryStone(Event):
    def trigger(self) -> None:
        options = [
            Option(
                name=LocalStr(f"events.sensory_stone.recall_{count}"),
                detail=LocalStr(f"events.sensory_stone.recall_{count}_detail"),
                actions=[LambdaAction(self._show_memory), LambdaAction(self._recall, args=[count])],
            )
            for count in (1, 2, 3)
        ]
        add_actions([
            DisplayTextAction(text_key="events.sensory_stone.description"),
            InputRequestAction(title=LocalStr("events.sensory_stone.title"), options=options),
        ])

    def _show_memory(self) -> None:
        memories = [1, 2, 3, 4]
        get_rng("misc").shuffle(memories)
        add_action(DisplayTextAction(text_key=f"events.sensory_stone.memory_{memories[0]}"), to_front=True)

    def _recall(self, count: int) -> None:
        rewards = {index: colorless_reward_cards() for index in range(1, count + 1)}
        actions: list[Action] = []
        if count > 1:
            actions.append(LoseHPAction(amount=(count - 1) * 5))
        actions.append(LambdaAction(self._offer_rewards, args=[rewards]))
        add_actions(actions, to_front=True)

    def _offer_rewards(self, rewards: dict[int, list["Card"]]) -> None:
        if not rewards or game_state.player.is_dead():
            self.end_event()
            return
        options = [
            Option(
                name=LocalStr("events.sensory_stone.reward_number", number=index),
                actions=[LambdaAction(self._open_reward, args=[rewards, index])],
            )
            for index in rewards
        ]
        options.append(Option(
            name=LocalStr("events.sensory_stone.leave_rewards"),
            actions=[LambdaAction(self.end_event)],
        ))
        add_action(InputRequestAction(
            title=LocalStr("events.sensory_stone.rewards_title"),
            options=options,
        ), to_front=True)

    def _open_reward(self, rewards: dict[int, list["Card"]], index: int) -> None:
        options = card_reward_options(rewards[index], "deck", allow_singing_bowl=True)
        if not options:
            rewards.pop(index)
            self._offer_rewards(rewards)
            return
        for option in options:
            option.actions.append(LambdaAction(rewards.pop, args=[index]))
        # Backing out leaves this reward available when the reward list reopens.
        add_actions([
            InputRequestAction(
                title=LocalStr("ui.choose_random_card_to_add"),
                options=options,
                must_select=False,
            ),
            LambdaAction(self._offer_rewards, args=[rewards]),
        ], to_front=True)
