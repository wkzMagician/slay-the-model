from __future__ import annotations
from engine.random_streams import get_rng, StreamRandom

from typing import Any

from typing import cast

import pytest

from engine.game_flow import GameFlow
from engine.game_state import GameState
from actions.display import DisplayTextAction, InputRequestAction
from cards.colorless import Writhe
from events.base_event import Event
from events.dead_adventurer import DeadAdventurer
from events.hypnotizing_mushrooms import HypnotizingColoredMushrooms
from events.sensory_stone import SensoryStone
from events.the_mausoleum import TheMausoleum
from events.event_pool import EventPool
from relics.global_relics.common import Omamori
from relics.global_relics.uncommon import DarkstonePeriapt
from rooms.event import EventRoom
from rooms.rest import RestRoom
from tests.test_combat_utils import create_test_helper
from utils.types import RarityType, RoomType


def test_event_pool_respects_event_class_can_appear():
    class NeverEvent(Event):
        @classmethod
        def can_appear(cls) -> bool:
            return False

    pool = EventPool()
    pool.register_event(NeverEvent, event_id="never_event", acts=[1])

    assert pool.get_available_events(1) == []


def test_get_random_events_removes_selected_event_for_the_run(monkeypatch):
    import importlib

    from utils.random import get_random_events
    event_pool_module = importlib.import_module("events.event_pool")

    class OnceEvent(Event):
        pass

    pool = EventPool()
    pool.register_event(OnceEvent, event_id="once_event", acts=[1])
    monkeypatch.setattr(event_pool_module, "event_pool", pool)

    first = get_random_events(act=1, count=1)
    second = get_random_events(act=1, count=1)

    assert len(first) == 1
    assert isinstance(first[0], OnceEvent)
    assert second == []


def test_get_random_relic_defaults_to_current_character(monkeypatch):
    from utils.random import get_random_relic

    helper = create_test_helper()
    player = helper.create_player()
    player.namespace = "ironclad"
    helper.game_state.obtained_relics = set()

    class _BaseRelic:
        rarity = RarityType.COMMON

        def can_spawn(self) -> bool:
            return True

    class SilentRelic(_BaseRelic):
        namespace = "silent"

    class IroncladRelic(_BaseRelic):
        namespace = "ironclad"

    class AnyRelic(_BaseRelic):
        namespace = "any"

    registry = {
        "SilentRelic": SilentRelic,
        "IroncladRelic": IroncladRelic,
        "AnyRelic": AnyRelic,
    }

    monkeypatch.setattr("utils.random.list_registered", lambda kind: list(registry) if kind == "relic" else [])
    monkeypatch.setattr("utils.random.get_registered", lambda kind, name: registry.get(name) if kind == "relic" else None)
    monkeypatch.setattr(get_rng("relic"), "choice", lambda seq: seq[0])

    relic = get_random_relic()

    assert relic is not None
    assert relic.namespace != "silent"


def test_get_random_potion_rolls_rarity_before_sampling(monkeypatch):
    from utils.random import get_random_potion

    helper = create_test_helper()
    player = helper.create_player()
    player.character = "IRONCLAD"

    class CommonPotion:
        rarity = RarityType.COMMON
        category = "ironclad"

    class UncommonPotion:
        rarity = RarityType.UNCOMMON
        category = "ironclad"

    class RarePotion:
        rarity = RarityType.RARE
        category = "ironclad"

    registry = {
        "CommonPotion": CommonPotion,
        "UncommonPotion": UncommonPotion,
        "RarePotion": RarePotion,
    }

    monkeypatch.setattr("utils.random.list_registered", lambda kind: list(registry) if kind == "potion" else [])
    monkeypatch.setattr("utils.random.get_registered", lambda kind, name: registry.get(name) if kind == "potion" else None)
    monkeypatch.setattr(get_rng("potion"), "random", lambda: 0.8)
    monkeypatch.setattr(get_rng("potion"), "choice", lambda seq: seq[0])

    potion = get_random_potion()

    assert potion is not None
    assert potion.rarity == RarityType.UNCOMMON


def test_event_room_stays_until_event_ends():
    room = EventRoom()

    class DummyEvent:
        event_ended = False

        def trigger(self):
            return None

    event = DummyEvent()
    room._trigger_event(event)

    assert room.triggered_event is event
    assert room.should_leave is False


def test_game_flow_does_not_leave_room_until_should_leave_is_true():
    gs = GameState()
    flow = GameFlow()

    class DummyRoom:
        should_leave = False

        def __init__(self):
            self.init_calls = 0
            self.enter_calls = 0
            self.leave_calls = 0

        def init(self):
            self.init_calls += 1

        def enter(self):
            self.enter_calls += 1
            return None

        def leave(self):
            self.leave_calls += 1

    room = DummyRoom()
    flow.current_room = room
    flow.flow_phase = "enter_room"

    flow._execute_enter_room_phase(gs)

    assert room.init_calls == 1
    assert room.enter_calls == 1
    assert room.leave_calls == 0
    assert flow.current_room is room
    assert flow.flow_phase == "enter_room"

    room.should_leave = True
    flow._execute_enter_room_phase(gs)

    assert room.init_calls == 1
    assert room.enter_calls == 1
    assert room.leave_calls == 1
    assert flow.current_room is None
    assert flow.flow_phase == "select_room"


def test_rest_room_runs_generic_relic_enter_hook():
    helper = create_test_helper()
    helper.create_player()

    called: dict[str, Any] = {"value": False}

    class DummyRelic:
        def onEnterRestRoom(self):
            called["value"] = True

    helper.game_state.player.relics = [DummyRelic()]

    room = RestRoom()
    room.enter()

    assert called["value"] is True


def test_act4_map_uses_five_room_sequence():
    from map.map_manager import MapManager

    manager = MapManager(seed=7, act_id=4)
    map_data = manager.generate_map()

    assert map_data.floor_count == 5
    assert [floor[0].room_type for floor in map_data.nodes] == [
        RoomType.REST,
        RoomType.MERCHANT,
        RoomType.ELITE,
        RoomType.BOSS,
        RoomType.VICTORY,
    ]


def test_juzu_bracelet_keeps_monster_counter_reset_when_monster_roll_is_redirected(monkeypatch):
    from map.map_manager import MapManager

    manager = MapManager(seed=11, act_id=1)
    manager.set_relic_effect("juzu_bracelet", True)
    manager.unknown_room_visits[RoomType.MONSTER] = 3

    monkeypatch.setattr(StreamRandom, "random_float", lambda _rng, _bound: 0.5)
    result = manager._resolve_unknown_type(7)

    assert result == RoomType.EVENT
    assert manager.unknown_room_visits[RoomType.MONSTER] == 0


def test_dead_adventurer_search_without_elite_rebuilds_event_menu(monkeypatch):
    helper = create_test_helper()
    helper.create_player()
    helper.game_state.floor_in_act = 11
    helper.game_state.ascension = 0
    helper.game_state.action_queue.clear()

    event = DeadAdventurer()

    monkeypatch.setattr(get_rng("misc"), "randint", lambda a, b: 99)

    event.trigger()

    menu = cast(InputRequestAction, helper.game_state.action_queue.queue[-1])
    assert isinstance(menu, InputRequestAction)

    choices = iter([[0], [1]])
    monkeypatch.setattr(helper.game_state, "_resolve_debug_selection", lambda request: next(choices))
    helper.game_state.drive_actions()
    assert event.search_count == 1 and event.event_ended


def test_event_end_marks_current_event_room_for_leave():
    helper = create_test_helper()
    helper.create_player()

    room = EventRoom()
    event = Event()
    room.triggered_event = event
    helper.game_state.current_room = room

    event.end_event()

    assert event.event_ended is True
    assert room.should_leave is True


@pytest.mark.parametrize(
    "ascension,seed,opened,reward,held,expected_curse,charges,health_gain",
    [
        (14, 3, True, "Anchor", None, False, [], 0),
        (14, 0, True, "Anchor", None, True, [], 0),
        (15, 3, True, "Anchor", Omamori, False, [1], 0),
        (15, 3, True, "Omamori", DarkstonePeriapt, True, [2], 6),
        (15, 3, True, "DarkstonePeriapt", None, True, [], 6),
        (15, 3, False, "Omamori", Omamori, False, [2], 0),
    ],
)
def test_mausoleum_curse_roll_and_relic_order(
    monkeypatch, ascension, seed, opened, reward, held, expected_curse, charges, health_gain,
):
    helper = create_test_helper()
    player = helper.create_player(hp=40)
    state = helper.game_state
    state.ascension = ascension
    state.config.auto_select = False
    if held is not None:
        player.relics.append(held())
    initial_relics = len(player.relics)

    misc, card_random, relic = (state.random_streams[name] for name in ("misc", "card_random", "relic"))
    misc.seed(seed)
    expected_misc = StreamRandom(seed)
    card_random_before = card_random.export_state()
    tier, tier_seed = ("UNCOMMON", 1) if reward == "DarkstonePeriapt" else ("COMMON", 2)
    relic.seed(tier_seed)
    state.relic_pools.remaining[tier] = [reward]
    event = TheMausoleum()
    room = EventRoom()
    room.selected_event = event
    state.current_room = room

    def choose(request):
        assert misc.counter == relic.counter == 0
        assert request.options[0].detail.kwargs["chance"] == (100 if ascension >= 15 else 50)
        return [0 if opened else 1]

    monkeypatch.setattr(state, "_resolve_debug_selection", choose)
    room.enter()
    assert state.drive_actions() is None
    if opened:
        expected_misc.random_boolean()
    assert misc.export_state() == expected_misc.export_state()
    assert card_random.export_state() == card_random_before
    assert relic.counter == int(opened)
    assert [getattr(r, "idstr", None) for r in player.relics[initial_relics:]] == ([reward] if opened else [])
    assert sum(isinstance(card, Writhe) for card in player.deck) == int(expected_curse)
    omamori = [cast(Omamori, r) for r in player.relics if isinstance(r, Omamori)]
    assert [ward.curses_to_negate for ward in omamori] == charges
    assert (player.hp, player.max_hp) == (40 + health_gain, 80 + health_gain)
    assert event.event_ended and room.should_leave


@pytest.mark.parametrize("count", [1, 2, 3])
def test_sensory_stone_draws_and_displays_one_memory_before_recall_effects(monkeypatch, count):
    helper = create_test_helper()
    player = helper.create_player(hp=40)
    before = len(player.deck)
    state = helper.game_state
    state.config.auto_select = False
    misc = state.random_streams["misc"]
    misc.seed(42)
    memories = []
    display = DisplayTextAction.execute

    def observe_text(action: DisplayTextAction) -> None:
        if action.text_key.startswith("events.sensory_stone.memory_"):
            memories.append((action.text_key, misc.counter, player.hp, len(player.card_manager.get_pile("hand"))))
        display(action)

    def choose(request):
        if misc.counter == 0:
            assert len(request.options) == 3
            return [count - 1]
        return [0]

    monkeypatch.setattr(DisplayTextAction, "execute", observe_text)
    monkeypatch.setattr(state, "_resolve_debug_selection", choose)
    room = EventRoom()
    room.selected_event = SensoryStone()
    state.current_room = room
    room.enter()

    assert state.drive_actions() is None
    assert memories == [("events.sensory_stone.memory_4", 1, 40, 0)]
    assert misc.counter == 1
    assert misc.random_long() == -1850319953427250933
    assert player.hp == 40 - (count - 1) * 5
    assert not player.card_manager.get_pile("hand")
    assert len(player.deck) == before + count
    assert room.should_leave


def test_hypnotizing_mushrooms_option_ends_event():
    helper = create_test_helper()
    helper.create_player()
    helper.game_state.floor_in_act = 11
    helper.game_state.action_queue.clear()
    hp_rng = helper.game_state.random_streams["monster_hp"]
    before = hp_rng.export_state()

    event = HypnotizingColoredMushrooms()
    event.trigger()

    menu = cast(InputRequestAction, helper.game_state.action_queue.queue[-1])
    assert isinstance(menu, InputRequestAction)

    for action in menu.options[1].actions:
        action.execute()

    assert event.event_ended is True
    assert hp_rng.export_state() == before


def test_hypnotizing_mushrooms_option_text_describes_effects():
    helper = create_test_helper()
    helper.create_player()
    helper.game_state.floor_in_act = 11
    helper.game_state.action_queue.clear()

    event = HypnotizingColoredMushrooms()
    event.trigger()

    menu = cast(InputRequestAction, helper.game_state.action_queue.queue[-1])
    assert isinstance(menu, InputRequestAction)

    option_details = [str(getattr(option, "detail", "")) for option in menu.options]

    assert any("Odd Mushroom" in text for text in option_details)
    assert any("25%" in text and "Parasite" in text for text in option_details)


def test_we_meet_again_option_text_describes_trade_effects():
    from events.we_meet_again import WeMeetAgain
    from cards.ironclad.inflame import Inflame
    from potions.global_potions import FruitJuice

    helper = create_test_helper()
    player = helper.create_player()
    player.gold = 100
    player.potions.append(FruitJuice())
    player.card_manager.deck.append(Inflame())
    helper.game_state.action_queue.clear()
    event = WeMeetAgain()
    event.trigger()
    menu = cast(InputRequestAction, helper.game_state.action_queue.queue[-1])
    assert all(option.enabled for option in menu.options)
    texts = [str(option.name).lower() for option in menu.options]

    assert "fruit juice" in texts[0] and "random relic" in texts[0]
    assert str(event.gold_amount) in texts[1] and "random relic" in texts[1]
    assert "inflame" in texts[2] and "random relic" in texts[2]
