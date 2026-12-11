"""A12 regressions through real event rooms and menu actions."""

from itertools import chain
from typing import cast

import pytest

from actions.combat import HealAction
from actions.map_selection import MoveToMapNodeAction
from cards.colorless.apparition import Apparition
from cards.colorless.necronomicurse import Necronomicurse
from cards.ironclad.offering import Offering
from cards.ironclad.strike import Strike
from engine.game_flow import GameFlow
from engine.game_state import game_state
from engine.messages import FloorClimbedMessage
from events.bonfire_spirits import BonfireSpirits
from events.council_of_ghosts import CouncilOfGhosts
from events.cursed_tome import CursedTome
from events.face_trader import FaceTrader
from events.golden_idol import GoldenIdolEvent
from events.golden_shrine import GoldenShrine
from events.knowing_skull import KnowingSkull
from events.secret_portal import SecretPortal
from events.shining_light import ShiningLight
from events.the_library import TheLibrary
from events.vampires import Vampires
from localization import LocalStr
from relics.character.ironclad import MagicFlower
from relics.global_relics.event import GoldenIdol
from relics.global_relics.rare import WingBoots
from rooms.combat import CombatRoom
from rooms.event import EventRoom
from tests.test_a04_power_lifecycle import run
from tests.test_a05_block_and_cleanup import observe_messages
from tests.test_combat_choice_protocols import prepare
from tests.test_designer_joust_protocol import choose, next_menu, open_event
from utils.types import RoomType


@pytest.mark.parametrize(
    "factory,ascension,max_hp,option,key,preview,hp_before,hp_after,max_after,gold_gain",
    [
        (ShiningLight, 14, 68, 0, "hp", 14, 60, 46, 68, 0),
        (ShiningLight, 15, 75, 0, "hp", 23, 60, 37, 75, 0),
        (TheLibrary, 14, 66, 1, "heal", 22, 10, 32, 66, 0),
        (TheLibrary, 15, 68, 1, "heal", 14, 10, 24, 68, 0),
        (FaceTrader, 14, 80, 0, "hp", 8, 70, 62, 80, 75),
        (FaceTrader, 15, 80, 0, "hp", 8, 70, 62, 80, 50),
        (FaceTrader, 20, 7, 0, "hp", 1, 6, 5, 7, 50),
        (CouncilOfGhosts, 14, 65, 0, "hp", 33, 60, 32, 32, 0),
        (CouncilOfGhosts, 15, 66, 0, "hp", 33, 10, 10, 33, 0),
        (CouncilOfGhosts, 15, 1, 0, "hp", 0, 1, 1, 1, 0),
        (Vampires, 14, 65, 0, "hp", 20, 60, 45, 45, 0),
        (Vampires, 15, 70, 0, "hp", 21, 10, 10, 49, 0),
        (Vampires, 20, 1, 0, "hp", 0, 1, 1, 1, 0),
        (GoldenShrine, 14, 80, 0, "gold", 100, 50, 50, 80, 100),
        (GoldenShrine, 15, 80, 0, "gold", 50, 50, 50, 80, 50),
    ],
)
def test_event_preview_and_actual_cost_or_reward_agree(
    factory, ascension, max_hp, option, key, preview, hp_before, hp_after, max_after, gold_gain,
):
    player = game_state.player
    player.max_hp = max_hp
    player.hp = hp_before
    player.deck = [Strike(), Strike()]
    gold = player.gold
    game_state.ascension = ascension
    room = open_event(factory())
    menu = next_menu()
    assert cast(LocalStr, menu.options[option].detail).kwargs[key] == preview
    choose(option)
    assert game_state.drive_actions() is None and room.should_leave
    assert (player.hp, player.max_hp, player.gold) == (hp_after, max_after, gold + gold_gain)


@pytest.mark.parametrize("ascension", [14, 15])
@pytest.mark.parametrize("max_hp", [1, 7])
def test_golden_idol_hiding_costs_at_least_one_and_caps_actual_max_hp(ascension, max_hp):
    game_state.ascension = ascension
    player = game_state.player
    player.max_hp = max_hp
    player.hp = max_hp
    room = open_event(GoldenIdolEvent())
    choose(0)
    trap = next_menu()
    assert cast(LocalStr, trap.options[2].detail).kwargs["hp"] == 1
    choose(2)
    assert game_state.drive_actions() is None and room.should_leave
    assert player.hp == player.max_hp == max(1, max_hp - 1)
    assert any(isinstance(relic, GoldenIdol) for relic in player.relics)


@pytest.mark.parametrize("base,expected", [(1, 2), (4, 6), (7, 11)])
@pytest.mark.parametrize("in_combat", [False, True])
def test_magic_flower_rounds_each_heal_in_combat(base, expected, in_combat):
    player, _ = prepare()
    if not in_combat:
        game_state.combat = None
    player.hp = 10
    player.relics.append(MagicFlower())
    run(HealAction(amount=base))
    assert player.hp == 10 + (expected if in_combat else base)


@pytest.mark.parametrize("card_type,expected_hp,expected_max", [(Apparition, 25, 80), (Offering, 90, 90)])
def test_bonfire_requires_offering_and_distinguishes_special_from_rare(card_type, expected_hp, expected_max):
    player = game_state.player
    player.max_hp = 80
    player.hp = 20
    card = card_type()
    player.deck = [card]
    room = open_event(BonfireSpirits())
    menu = next_menu()
    assert menu.must_select and len(menu.options) == 1
    choose(0)
    assert game_state.drive_actions() is None and room.should_leave
    assert (player.hp, player.max_hp, player.deck) == (expected_hp, expected_max, [])


def test_bonfire_with_no_legal_cards_ends_without_a_selection(monkeypatch):
    player = game_state.player
    card = Strike()
    card.bottled = True
    player.deck = [card, Necronomicurse()]

    def unexpected_menu(_):
        pytest.fail("Bonfire should finish without a menu")

    monkeypatch.setattr(game_state, "_resolve_debug_selection", unexpected_menu)
    room = open_event(BonfireSpirits())
    assert game_state.drive_actions() is None and room.should_leave
    assert player.deck[0] is card and len(player.deck) == 2


@pytest.mark.parametrize("ascension", [14, 15])
def test_cursed_tome_reading_has_no_free_exit_after_initial_choice(ascension):
    game_state.ascension = ascension
    player = game_state.player
    hp = player.hp
    before = game_state.random_streams["misc"].export_state()
    room = open_event(CursedTome())
    assert len(next_menu().options) == 2
    choose(0)
    for cost, remaining in [(2, hp - 1), (3, hp - 3)]:
        menu = next_menu()
        assert len(menu.options) == 1
        assert cast(LocalStr, menu.options[0].detail).kwargs["hp"] == cost
        assert player.hp == remaining
        choose(0)
    final = next_menu()
    assert len(final.options) == 2
    assert cast(LocalStr, final.options[0].detail).kwargs["hp"] == (15 if ascension == 15 else 10)
    choose(1)
    assert game_state.drive_actions() is None and room.should_leave
    assert player.hp == hp - 9
    assert game_state.random_streams["misc"].export_state() == before


@pytest.mark.parametrize("automatic", [False, True])
def test_knowing_skull_uses_the_same_finite_choice_sequence_with_or_without_auto(automatic, monkeypatch):
    player = game_state.player
    player.hp = 50
    gold = player.gold
    game_state.config.auto_select = automatic
    choices = iter([1, 1, 3])
    monkeypatch.setattr(game_state, "_resolve_debug_selection", lambda request: [next(choices)])
    room = open_event(KnowingSkull())
    assert game_state.drive_actions() is None and room.should_leave
    assert (player.hp, player.gold) == (31, gold + 180)
    assert list(choices) == []


def test_knowing_skull_default_debug_policy_reserves_hp_to_leave():
    player = game_state.player
    player.hp = 21
    game_state.config.auto_select = True
    game_state.config.debug["select_type"] = "first"
    room = open_event(KnowingSkull())
    assert game_state.drive_actions() is None and room.should_leave
    assert player.hp == 2 and len(player.potions) == 2


@pytest.mark.parametrize("ascension", [0, 20])
@pytest.mark.parametrize("enter", [False, True])
def test_secret_portal_reaches_first_boss_or_keeps_normal_path(ascension, enter, monkeypatch):
    game_state.current_act = 3
    game_state.ascension = ascension
    game_state.initialize_map()
    data = game_state.map_data
    origin = next(node for node in chain.from_iterable(data.nodes[3:10])
                  if node.room_type == RoomType.UNKNOWN and node.connections_up)
    boss = next(node for node in chain.from_iterable(data.nodes) if node.room_type == RoomType.BOSS)
    act_start = game_state.map_manager._get_act_start_floor(3)
    data.set_current_position(origin.floor - act_start, origin.position)
    game_state.current_floor = origin.floor
    boots = WingBoots()
    charges = boots.charges
    game_state.player.relics.append(boots)
    event = SecretPortal()
    room = EventRoom()
    game_state.current_room = room
    flow = GameFlow()
    flow.current_room = room
    flow.flow_phase = "enter_room"
    menus = []

    def select(request):
        menus.append(request)
        return [int(not enter)] if len(menus) == 1 else [0]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    monkeypatch.setattr("rooms.event.get_random_events", lambda **_: [event])
    messages = observe_messages(monkeypatch)
    assert flow._execute_enter_room_phase(game_state) is None
    assert event.event_ended and flow.flow_phase == "select_room"
    assert flow._execute_select_room_phase(game_state) is None
    assert flow.flow_phase == "enter_room" and not game_state.skip_to_boss
    assert boots.charges == charges and len(data.visited_path) == 2
    destination = data.get_current_node()
    assert destination is not None
    assert game_state.current_floor == destination.floor
    assert [m.floor for m in messages if isinstance(m, FloorClimbedMessage)] == [destination.floor]
    if enter:
        assert len(menus) == 1 and destination is boss
        assert isinstance(flow.current_room, CombatRoom)
        assert flow.current_room.room_type == RoomType.BOSS and flow.current_room.enemies
    else:
        assert len(menus) == 2 and destination.floor == origin.floor + 1
        assert any(isinstance(a, MoveToMapNodeAction) for option in menus[1].options for a in option.actions)
