"""Prepared histories and independent source order lists through consumers."""
import json
from pathlib import Path
from typing import cast

import pytest

from events.event_pool import EventPool
from map.encounter_pool import EncounterPool
from engine.game_state import game_state
from engine.random_streams import RandomStreams, StreamRandom
from utils.types import RoomType

ORDER = json.loads((Path(__file__).parent / "fixtures/original_event_order.json").read_text())


@pytest.mark.parametrize("act", [1, 2, 3])
@pytest.mark.parametrize("count", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("seed", [1, 42, 523])
def test_native_room_factory_consumes_chapter_queue_without_a_new_roll(act, count, seed):
    game_state.current_act = act
    game_state.random_streams = RandomStreams(seed)
    game_state.initialize_map()
    pool = game_state.map_manager.encounter_pool
    before = pool.rng.export_state()
    queue = pool.normal_queue.copy()
    from rooms.combat import CombatRoom

    for index in range(count + 1):
        room = game_state.map_manager._create_room_instance(RoomType.MONSTER, floor_in_act=index + 1)
        assert isinstance(room, CombatRoom)
        combat_room = cast(CombatRoom, room)
        expected_pool = pool.easy_pool if index < (3 if act == 1 else 2) else pool.hard_pool
        assert combat_room.enemies
        assert combat_room.encounter_name == queue[index]
        assert combat_room.encounter_name in expected_pool
    assert pool.normal_queue == queue[count + 1:]
    assert pool.rng.export_state() == before


@pytest.mark.parametrize("ascension", range(21))
@pytest.mark.parametrize("act,floor,encounter", [
    (2, 18, "Spheric Guardian"),
    (2, 21, "Sentry and Spheric Guardian"),
    (3, 38, "Spheric Guardian and 2 Shapes"),
])
def test_spheric_guardian_does_not_consume_room_hp_rng(ascension, act, floor, encounter):
    game_state.ascension = ascension
    streams = RandomStreams(42)
    streams.enter_room(floor)
    pool = EncounterPool(42, act_id=act, streams=streams)
    pool.normal_queue = [encounter]
    hp_reference = StreamRandom(42 + floor)
    expected = []
    ranges = {
        "Sentry": (39, 45) if ascension >= 8 else (38, 42),
        "Spiker": (44, 60) if ascension >= 7 else (42, 56),
        "Repulsor": (31, 38) if ascension >= 7 else (29, 35),
        "Exploder": (30, 35) if ascension >= 7 else (30, 30),
    }
    if encounter.startswith("Sentry"):
        expected.append(("Sentry", hp_reference.randint(*ranges["Sentry"])))
    elif act == 3:
        misc_reference = StreamRandom(42 + floor)
        for _ in range(2):
            shape = misc_reference.choice(("Spiker", "Repulsor", "Exploder"))
            expected.append((shape, hp_reference.randint(*ranges[shape])))
    expected.append(("SphericGuardian", 20))

    enemies, name = pool.get_normal_encounter(floor)
    assert name == encounter and not pool.normal_queue
    assert [(type(enemy).__name__, enemy.hp) for enemy in enemies] == expected
    assert [enemy.max_hp for enemy in enemies] == [hp for _, hp in expected]
    assert streams["monster_hp"].export_state() == hp_reference.export_state()


def test_chapter_three_boss_rooms_read_both_prepared_slots():
    game_state.current_act = 3
    game_state.ascension = 20
    game_state.random_streams = RandomStreams(0)
    game_state.initialize_map()
    manager = game_state.map_manager
    pool = manager.encounter_pool
    before = pool.rng.export_state()
    from rooms.combat import CombatRoom

    rooms = [cast(CombatRoom, manager._create_room_instance(RoomType.BOSS, floor_in_act=floor))
             for floor in (16, 17)]

    assert [room.encounter_name for room in rooms] == ["Awakened One", "Donu and Deca"]
    assert pool.rng.export_state() == before


@pytest.mark.parametrize("act,last,excluded", [
    (1, "2 Louse", {"3 Louse"}), (1, "Small Slimes", {"Large Slime", "Swarm of Slimes"}),
    (1, "Looter", {"Exordium Thugs"}),
    (2, "Spheric Guardian", {"Sentry and Spheric Guardian"}),
    (2, "3 Byrds", {"Chosen and Byrds"}),
    (2, "Chosen", {"Chosen and Byrds", "Cultist and Chosen"}),
    (3, "3 Shapes", {"4 Shapes"}),
])
@pytest.mark.parametrize("first", [False, True])
def test_first_strong_exclusions_are_chapter_specific(monkeypatch, act, last, excluded, first):
    pool = EncounterPool(42, act_id=act)
    seen = []
    choose = pool.rng.choices

    def observe(values, **kwargs):
        seen.append(set(values))
        return choose(values, **kwargs)

    monkeypatch.setattr(pool.rng, "choices", observe)
    count = (3 if act == 1 else 2) + (0 if first else 1)
    enemies, name = pool.get_normal_encounter(5, encounter_count=count, encounter_history=[last])
    expected = set(pool.hard_pool) - {last} - (excluded if first else set())
    assert seen == [expected]
    assert name in expected and enemies


@pytest.mark.parametrize("history", [[], ["Looter"], ["Red Slaver", "Large Slime"]])
def test_blue_slaver_real_selection_weight_is_two(monkeypatch, history):
    pool = EncounterPool(42, act_id=1)
    seen = []
    choose = pool.rng.choices

    def observe(values, weights, **kwargs):
        seen.append(dict(zip(values, weights)))
        return choose(values, weights=weights, **kwargs)

    monkeypatch.setattr(pool.rng, "choices", observe)
    pool.get_normal_encounter(10, encounter_count=8, encounter_history=history)
    expected = {"Gang of Gremlins": 1, "Large Slime": 2, "Swarm of Slimes": 1,
                "Exordium Thugs": 1.5, "Exordium Wildlife": 1.5, "Blue Slaver": 2,
                "Red Slaver": 1, "3 Louse": 2, "2 Fungi Beasts": 2, "Looter": 2}
    expected = {key: weight for key, weight in expected.items() if key not in history[-2:]}
    assert seen == [expected]


class DummyEvent:
    pass


@pytest.mark.parametrize("reference", ORDER)
@pytest.mark.parametrize("reverse", [False, True])
def test_source_event_order_survives_registration_filtering_and_removal(reference, reverse):
    act = reference["act"] or 1
    pool = EventPool(seed=42)
    category = {"eventList": "event", "shrineList": "shrine", "specialOneTimeEventList": "special"}[reference["kind"]]
    ids = reference["project_ids"]
    enabled = {key: True for key in ids}
    for key in reversed(ids) if reverse else ids:
        pool.register_event(DummyEvent, key, acts=act, category=category,
                            requires_condition=lambda key=key: enabled[key])
    pool._get_state().enter_act(act)
    assert [m.event_id for m in pool.get_available_events(act)] == ids
    removed = ids[len(ids) // 2]
    pool.mark_event_used(removed)
    enabled[ids[0]] = False
    assert [m.event_id for m in pool.get_available_events(act)] == [key for key in ids if key not in (removed, ids[0])]
    before = pool._get_state().rng.getstate()
    assert pool.get_events_by_act(act) == ids
    assert pool._get_state().rng.getstate() == before


def test_actual_event_draw_receives_original_exordium_candidates(monkeypatch):
    reference = next(r for r in ORDER if r["act"] == 1 and r["kind"] == "eventList")
    pool = EventPool(seed=42)
    for key in reversed(reference["project_ids"]):
        pool.register_event(DummyEvent, key)
    rng = pool._get_state().rng
    choose = rng.choice
    seen = []

    def observe(values):
        seen.append([metadata.event_id for metadata in values])
        return choose(values)

    monkeypatch.setattr(rng, "choice", observe)
    chosen = pool.draw_metadata(1)
    assert seen == [reference["project_ids"]]
    assert chosen is not None
    assert [m.event_id for m in pool.get_available_events(1)] == [key for key in reference["project_ids"] if key != chosen.event_id]
