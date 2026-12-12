"""Appearance rules for winding halls, the nest, forgotten altar, and pleading vagrant."""

from typing import cast

import pytest

from actions.card import AddCardAction
from actions.combat import LoseMaxHPAction, ModifyMaxHpAction
from actions.combat_damage import HealAction, LoseHPAction
from actions.display import InputRequestAction
from actions.reward import AddGoldAction, AddRelicAction, LoseGoldAction
from cards.colorless.decay import Decay
from cards.colorless.madness import Madness
from cards.colorless.writhe import Writhe
from engine.game_state import game_state
from events.event_pool import event_pool
from events.forgotten_altar import ForgottenAltar
from events.pleading_vagrant import PleadingVagrant
from events.the_nest import TheNest
from events.winding_halls import WindingHalls
from localization import LocalStr
from relics.global_relics.event import BloodyIdol, GoldenIdol
from tests.test_combat_utils import create_test_helper


def _available(act: int) -> set[type]:
    return {metadata.event_class for metadata in event_pool.get_available_events(act)}


def _input_request() -> InputRequestAction:
    request = next(
        action
        for action in game_state.action_queue.queue
        if isinstance(action, InputRequestAction)
    )
    return cast(InputRequestAction, request)


def _options(event) -> list:
    game_state.action_queue.clear()
    event.trigger()
    return list(_input_request().options)


def test_act_events_appear_below_ascension_15_and_without_gold():
    helper = create_test_helper()
    helper.create_player()
    game_state.ascension = 0
    game_state.player.gold = 0

    act_2 = _available(2)
    act_3 = _available(3)

    assert TheNest in act_2
    assert ForgottenAltar in act_2
    assert PleadingVagrant in act_2
    assert WindingHalls in act_3


def test_ascension_changes_amounts_without_hiding_the_events():
    helper = create_test_helper()
    helper.create_player()
    game_state.ascension = 15
    game_state.player.gold = 0

    assert TheNest in _available(2)
    assert WindingHalls in _available(3)

    nest_gold = next(
        action
        for option in _options(TheNest())
        for action in option.actions
        if isinstance(action, AddGoldAction)
    )
    assert nest_gold.amount == 50


@pytest.mark.parametrize(("ascension", "maximum", "amounts"), [
    (0, 70, (9, 18, 4)),
    (14, 71, (9, 18, 4)),
    (15, 81, (15, 16, 4)),
    (20, 78, (14, 16, 4)),
    (20, 2, (0, 0, 0)),
])
@pytest.mark.parametrize("option_index", [0, 1, 2])
def test_winding_halls_previews_and_applies_rounded_amounts(ascension, maximum, amounts, option_index):
    player = create_test_helper().create_player()
    game_state.ascension = ascension
    player.max_hp = maximum
    player.hp = maximum // 2 if option_index == 1 else maximum
    player.block = 100
    before = player.hp
    deck = list(player.deck)
    option = _options(WindingHalls())[option_index]
    amount = amounts[option_index]
    action = option.actions[0]
    assert isinstance(action, (LoseHPAction, HealAction, LoseMaxHPAction)[option_index])
    assert action.amount == amount
    assert isinstance(option.detail, LocalStr)
    assert option.detail.kwargs == {("hp", "heal", "hp")[option_index]: amount}

    game_state.action_queue.clear()
    game_state.add_actions(option.actions)
    game_state.drive_actions()

    expected_maximum = maximum - amount if option_index == 2 else maximum
    expected_hp = (before - amount, min(maximum, before + amount), min(expected_maximum, before))[option_index]
    assert player.hp == expected_hp
    assert player.max_hp == expected_maximum
    assert player.block == 100
    assert list(player.deck)[:len(deck)] == deck
    assert tuple(type(card) for card in list(player.deck)[len(deck):]) == (
        (Madness, Madness), (Writhe,), (),
    )[option_index]


def test_forgotten_altar_has_no_leave_and_keeps_the_three_offerings():
    helper = create_test_helper()
    player = helper.create_player()
    idol = GoldenIdol()
    player.relics.append(idol)
    game_state.ascension = 0

    options = _options(ForgottenAltar())

    assert len(options) == 3
    assert all(option.actions for option in options)
    assert any(
        any(isinstance(action, AddRelicAction) and action.replacing is idol and isinstance(action.relic, BloodyIdol)
            for action in option.actions)
        for option in options
    )
    sacrifice = next(
        option
        for option in options
        if any(isinstance(action, ModifyMaxHpAction) for action in option.actions)
    )
    hp_loss = next(
        action for action in sacrifice.actions if isinstance(action, LoseHPAction)
    )
    assert hp_loss.amount == 20
    assert any(
        any(isinstance(action, AddCardAction) and isinstance(action.card, Decay)
            for action in option.actions)
        for option in options
    )

    game_state.ascension = 15
    ascended = _options(ForgottenAltar())
    ascended_loss = next(
        action
        for option in ascended
        for action in option.actions
        if isinstance(action, LoseHPAction)
    )
    assert ascended_loss.amount == 28


@pytest.mark.parametrize("ascension,max_hp,cost", [(14, 66, 17), (15, 70, 25), (20, 76, 27)])
def test_altar_sacrifice_uses_the_rounded_cost_before_increasing_max_hp(ascension, max_hp, cost):
    helper = create_test_helper()
    player = helper.create_player(hp=42, max_hp=max_hp)
    game_state.ascension = ascension
    sacrifice = next(option for option in _options(ForgottenAltar())
                     if option.name.key == "events.forgotten_altar.sacrifice")
    assert str(cost) in sacrifice.detail.resolve()
    game_state.action_queue.clear()
    game_state.add_actions(sacrifice.actions)

    game_state.drive_actions()

    assert (player.hp, player.max_hp) == (42 + 5 - cost, max_hp + 5)


def test_pleading_vagrant_hides_the_gold_offer_until_the_player_can_pay():
    helper = create_test_helper()
    helper.create_player()
    game_state.player.gold = 0

    broke = _options(PleadingVagrant())
    assert any(not option.enabled for option in broke)
    assert any(option.enabled and option.actions for option in broke)
    assert any(option.enabled and not option.actions for option in broke)

    game_state.player.gold = 85
    paid = _options(PleadingVagrant())
    offer = next(
        option
        for option in paid
        if any(isinstance(action, LoseGoldAction) for action in option.actions)
    )
    assert offer.enabled
