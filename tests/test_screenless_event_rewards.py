"""Screenless relic selection through the remaining event reward paths."""
from typing import cast

import pytest

from actions.combat import StartFightAction
from actions.reward import AddRelicAction
from cards.ironclad.anger import Anger
from cards.ironclad.inflame import Inflame
from cards.ironclad.shrug_it_off import ShrugItOff
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from events.dead_adventurer import DeadAdventurer
from events.mysterious_sphere import MysteriousSphere
from events.pleading_vagrant import PleadingVagrant
from events.scrap_ooze import ScrapOoze
from events.the_mausoleum import TheMausoleum
from events.we_meet_again import WeMeetAgain
from events.wheel_of_change import WheelOfChange
from potions.global_potions import SwiftPotion
from tests.test_designer_joust_protocol import choose, next_menu, open_event


def seed_for(predicate):
    return next(seed for seed in range(512) if predicate(StreamRandom(seed)))


def prepare_inventory():
    player = game_state.player
    player.relics = []
    player.potions.clear()
    player.potions.append(SwiftPotion())
    # Keep one eligible card of each type after agreeing to give up a card.
    player.deck = [factory() for factory in (Anger, ShrugItOff, Inflame) for _ in range(2)]
    player.gold = 100


def seed_misc_for(event, *, success=True):
    predicate = {
        DeadAdventurer: lambda rng: (rng.random_int(99) >= 25) == success,
        ScrapOoze: lambda rng: (rng.random_int(99) >= 74) == success,
        WheelOfChange: lambda rng: (rng.random_int(5) == 1) == success,
    }.get(type(event))
    if predicate is not None:
        game_state.random_streams["misc"].seed(seed_for(predicate))


REWARD_PATHS = [
    (DeadAdventurer, 0), (ScrapOoze, 0), (PleadingVagrant, 0), (PleadingVagrant, 1),
    (TheMausoleum, 0), (WeMeetAgain, 0), (WeMeetAgain, 1), (WeMeetAgain, 2), (WheelOfChange, 0),
]

EXCLUDED = [
    ("Whetstone", "COMMON"),
    ("BottledFlame", "UNCOMMON"),
    ("BottledLightning", "UNCOMMON"),
    ("BottledTornado", "UNCOMMON"),
]


@pytest.mark.parametrize("factory,index", REWARD_PATHS)
@pytest.mark.parametrize("excluded,tier", EXCLUDED)
def test_event_screenless_rewards_skip_to_next_from_front(factory, index, excluded, tier):
    prepare_inventory()
    event = factory()
    if isinstance(event, DeadAdventurer):
        event.rewards = ["relic"]
    seed_misc_for(event)
    seed = seed_for(lambda rng: rng.random_int(99) < 50) if tier == "COMMON" else seed_for(
        lambda rng: 50 <= rng.random_int(99) < 83
    )
    rng = game_state.random_streams["relic"]
    rng.seed(seed)
    reference = StreamRandom(seed)
    reference.random_int(99)
    pool = game_state.relic_pools.remaining
    pool[tier] = [excluded, "Calipers", "ThreadAndNeedle"]

    open_event(event)
    next_menu()
    assert rng.counter == 0
    choose(index)
    if isinstance(event, DeadAdventurer):
        next_menu()
    else:
        assert game_state.drive_actions() is None

    assert [getattr(relic, "idstr") for relic in game_state.player.relics] == ["Calipers"]
    assert pool[tier] == ["ThreadAndNeedle"]
    assert rng.export_state() == reference.export_state()
    assert rng.random_int(1000) == reference.random_int(1000)


@pytest.mark.parametrize("factory", [DeadAdventurer, MysteriousSphere])
def test_event_combat_reserves_the_original_reward_type_before_fighting(factory):
    prepare_inventory()
    event = factory()
    if isinstance(event, DeadAdventurer):
        event.rewards = ["relic"]
    seed_misc_for(event, success=False)
    pool = game_state.relic_pools.remaining
    pool["COMMON"] = ["Whetstone", "Anchor"]
    pool["RARE"] = ["Whetstone", "Calipers", "ThreadAndNeedle"]
    seed = seed_for(lambda rng: rng.random_int(99) < 50)
    rng = game_state.random_streams["relic"]
    rng.seed(seed)
    reference = StreamRandom(seed)

    open_event(event)
    choose(0)
    next_menu()
    assert rng.counter == 0
    choose(0)
    queue = game_state.action_queue
    while not isinstance(queue.queue[0], StartFightAction):
        queue.execute_next()
    fight = cast(StartFightAction, queue.queue[0])
    actions = fight.victory_rewards if factory is DeadAdventurer else fight.victory_actions
    rewards = [action.relic.idstr for action in actions or [] if isinstance(action, AddRelicAction)]

    if factory is DeadAdventurer:
        reference.random_int(99)
        assert rewards == ["Whetstone"] and pool["COMMON"] == ["Anchor"]
    else:
        assert rewards == ["Calipers"] and pool["RARE"] == ["ThreadAndNeedle"]
    assert not game_state.player.relics
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("factory,index", [
    (DeadAdventurer, 1), (ScrapOoze, 1), (PleadingVagrant, 2), (TheMausoleum, 1),
    (WeMeetAgain, 3), (MysteriousSphere, 1), (WheelOfChange, 0),
])
def test_event_options_without_a_relic_do_not_consume_relic_rng(factory, index):
    prepare_inventory()
    event = factory()
    if factory is WheelOfChange:
        game_state.random_streams["misc"].seed(seed_for(lambda rng: rng.random_int(5) == 0))
    rng = game_state.random_streams["relic"]
    before = rng.export_state()
    open_event(event)
    choose(index)

    assert game_state.drive_actions() is None
    assert not game_state.player.relics
    assert rng.export_state() == before
