"""Regression coverage for event branching and run isolation."""
import random
import importlib
from unittest.mock import patch

import pytest

from config.game_config import GameConfig
from engine.game_state import game_state
from engine.event_pool_state import EventPoolState
from engine.random_streams import RandomStreams, StreamRandom
from events.event_pool import EventPool, event_pool
from events.secret_portal import SecretPortal
from events.the_cleric import TheClericEvent
from rooms.event import EventRoom


class DummyEvent:
    pass


@pytest.mark.parametrize(('roll', 'expected'), [(0.24999, 'shrine'), (0.25, 'event')])
def test_shrine_branch_boundary(roll: float, expected: str):
    rng = random.Random(7)
    pool = EventPool(rng=rng)
    for category in ('event', 'shrine'):
        pool.register_event(DummyEvent, category, category=category)
    with patch.object(rng, 'random', return_value=roll):
        selected = pool.draw_metadata()
    assert selected is not None
    assert selected.event_id == expected


@pytest.mark.parametrize('category', ['event', 'shrine', 'special'])
def test_empty_branch_falls_back_and_consumption_lifecycle(category: str):
    pool = EventPool()
    pool.register_event(DummyEvent, 'only', category=category)
    assert pool.get_random_event(1) is DummyEvent
    assert pool.get_random_event(1) is None
    assert pool.get_random_event(2) is (None if category == 'special' else DummyEvent)
    pool.reset_unique_events()
    assert pool.get_random_event(1) is DummyEvent


def test_conditions_do_not_consume_and_excluded_events_never_draw():
    enabled = False
    pool = EventPool()
    pool.register_event(DummyEvent, 'temporary', requires_condition=lambda: enabled)
    pool.register_event(DummyEvent, 'excluded', category='excluded')
    pool.register_event(DummyEvent, 'zero', weight=0)
    assert pool.draw_metadata() is None
    enabled = True
    assert [m.event_id for m in pool.get_available_events()] == ['temporary']
    assert pool.get_random_event() is DummyEvent
    assert pool.draw_metadata() is None


def test_custom_event_keeps_weighted_selection_with_builtin_candidate():
    pool = EventPool(seed=0)
    pool.register_event(DummyEvent, "big_fish")
    pool.register_event(DummyEvent, "extension", weight=200)
    reference = StreamRandom(0)
    reference.random()
    expected = reference.choices(["big_fish", "extension"], weights=[100, 200])[0]

    selected = pool.draw_metadata()

    assert selected is not None and selected.event_id == expected
    assert pool._get_state().rng.getstate() == reference.getstate()


def test_seed_is_independent_of_registration_order_and_global_random():
    def draw(reverse: bool):
        pool = EventPool(seed=42)
        ids = list('abcdefgh')
        for key in reversed(ids) if reverse else ids:
            pool.register_event(DummyEvent, key)
        sequence = []
        for _ in ids:
            random.random()
            selected = pool.draw_metadata()
            assert selected is not None
            sequence.append(selected.event_id)
        return sequence
    assert draw(False) == draw(True)


def test_batch_api_uses_same_draw_and_stops_at_empty_pool():
    pool = EventPool()
    pool.register_event(DummyEvent, 'only')
    from utils.random import get_random_events
    with patch.object(importlib.import_module('events.event_pool'), 'event_pool', pool):
        assert len(get_random_events(1, 4)) == 1
        assert get_random_events(1, 1) == []


@pytest.mark.parametrize("seed,preferred", [(0, "big_fish"), (2, "golden_shrine")])
@pytest.mark.parametrize("available", [
    ("big_fish", "golden_shrine"), ("big_fish",), ("golden_shrine",), (),
])
def test_event_room_uses_local_stream_without_losing_pool_consumption(seed, preferred, available, monkeypatch):
    game_state.random_streams = RandomStreams(seed)
    shared = game_state.random_streams["event"]
    game_state.event_pool_state = event_state = EventPoolState(seed, shared)
    shared.random()  # The question mark was already resolved.
    before = shared.export_state()

    classes = {event_id: type(event_id, (), {}) for event_id in ("big_fish", "golden_shrine")}
    pool = EventPool(state_provider=lambda: event_state)
    for event_id in available:
        category = "shrine" if event_id == "golden_shrine" else "event"
        pool.register_event(classes[event_id], event_id, category=category)
    monkeypatch.setattr(importlib.import_module("events.event_pool"), "event_pool", pool)
    room = EventRoom()
    room.init()

    assert shared.export_state() == before
    if not available:
        assert room.selected_event is None
        assert not event_state.used_in_act
    else:
        selected = preferred if preferred in available else available[0]
        assert isinstance(room.selected_event, classes[selected])
        assert event_state.used_in_act == {selected}


def test_run_reset_and_chapter_transition_preserve_only_special_usage():
    game_state.begin_run()
    state = game_state.event_pool_state
    state.used_in_act.add('ordinary')
    state.used_once.add('special')
    game_state.current_act = 2
    game_state.initialize_map()
    assert state.used_in_act == set()
    assert state.used_once == {'special'}
    game_state.begin_run()
    assert state.used_once == set()


@pytest.mark.parametrize("enabled", [None, True, False])
@pytest.mark.parametrize("act", [1, 2, 3, 4])
def test_secret_portal_eligibility_uses_act_and_config(act, enabled, tmp_path):
    config_path = tmp_path / "config.yaml"
    setting = "{}" if enabled is None else f"secret_portal_enabled: {str(enabled).lower()}"
    config_path.write_text(setting, encoding="utf-8")
    game_state.config = GameConfig.load(config_path)
    game_state.current_act = act
    expected = act == 3 and enabled is not False
    assert SecretPortal.can_appear() is expected
    assert any(metadata.event_class is SecretPortal for metadata in event_pool.get_available_events(act)) is expected


def test_cleric_gold_threshold():
    game_state.current_act = 1
    game_state.player.gold = 34
    assert not TheClericEvent.can_appear()
    game_state.player.gold = 35
    assert TheClericEvent.can_appear()


def test_colosseum_uses_strict_original_map_midpoint():
    from events.the_colosseum import TheColosseum
    game_state.current_act = 2
    game_state.initialize_map()
    data = game_state.map_data
    assert data is not None
    data.set_current_position(8, 0)
    assert not TheColosseum.can_appear()
    data.set_current_position(9, 0)
    assert TheColosseum.can_appear()
    game_state.current_act = 1
    assert not TheColosseum.can_appear()


@pytest.mark.parametrize(('ascension', 'daily', 'expected'), [
    (0, False, True), (0, True, False), (1, False, True),
    (14, False, True), (15, False, False), (20, False, False),
])
def test_note_uses_current_ascension(ascension: int, daily: bool, expected: bool):
    from events.a_note_for_yourself import ANoteForYourself
    game_state.ascension = ascension
    game_state.config.daily_run = daily
    assert ANoteForYourself.can_appear() is expected


@pytest.mark.parametrize("character", ["Ironclad", "Silent", "Defect", "Watcher"])
def test_legacy_unlock_setting_does_not_limit_ascension(character, tmp_path):
    from events.a_note_for_yourself import ANoteForYourself
    from player.player_factory import create_player

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        f"character: {character}\nascension: 20\nhighest_unlocked_ascension: {{{character}: 0}}\n",
        encoding="utf-8",
    )
    game_state.config = GameConfig.load(config_path)
    assert game_state.config.ascension == 20
    game_state.player = create_player(character, ascension=game_state.config.ascension)
    assert not hasattr(game_state.config, "highest_unlocked_ascension")
    game_state.ascension = 14
    assert ANoteForYourself.can_appear()
