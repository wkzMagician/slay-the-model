"""Advanced menu ordering, exclusion rules and stream consumption."""
import gzip
import json
from pathlib import Path
from typing import cast

import pytest

from actions.card import ChooseAddRandomCardAction, TransformCardAction
from actions.combat import ModifyMaxHpAction
from actions.display import InputRequestAction
from actions.reward import AddPotionAction
from engine.card_pools import current_pools, definitions, original_id
from engine.game_state import game_state
from engine.random_streams import StreamRandom, current_streams
from localization import ConcatLocalStr, LocalStr
from player.player_factory import create_player
from potions.pool import catalog
from relics.global_relics.common import Omamori
from relics.global_relics.uncommon import FrozenEgg, MoltenEgg, ToxicEgg
from rooms.neo import NeoRewardRoom
from utils.types import RarityType

REFERENCE = json.loads(gzip.decompress(
    (Path(__file__).with_name("fixtures") / "neow_menu_protocol_reference.json.gz").read_bytes()
))
KEYS = {
    "THREE_CARDS": "choose_card_option",
    "ONE_RANDOM_RARE_CARD": "random_rare_card_option",
    "REMOVE_CARD": "remove_card_option",
    "UPGRADE_CARD": "upgrade_card_option",
    "TRANSFORM_CARD": "transform_card_option",
    "RANDOM_COLORLESS": "uncommon_colorless_option",
    "THREE_SMALL_POTIONS": "three_random_potions_option",
    "RANDOM_COMMON_RELIC": "random_common_relic_option",
    "TEN_PERCENT_HP_BONUS": "max_hp_option",
    "THREE_ENEMY_KILL": "neow_option",
    "HUNDRED_GOLD": "receive_100_gold_option",
    "TEN_PERCENT_HP_LOSS": "lose_max_hp_option",
    "NO_GOLD": "lose_all_gold_option",
    "CURSE": "obtain_curse_option",
    "PERCENT_DAMAGE": "take_damage_option",
    "RANDOM_COLORLESS_2": "choose_rare_colorless_card_option",
    "REMOVE_TWO": "remove_two_cards_option",
    "ONE_RARE_RELIC": "random_rare_relic_option",
    "THREE_RARE_CARDS": "choose_rare_card_option",
    "TWO_FIFTY_GOLD": "gain_250_gold_option",
    "TRANSFORM_TWO_CARDS": "transform_two_cards_option",
    "TWENTY_PERCENT_HP_BONUS": "big_max_hp_option",
    "BOSS_RELIC": "replace_starter_relic_option",
}


def open_menu(monkeypatch, *, advanced=True):
    game_state.run_history["reached_exordium_boss"] = advanced
    room = NeoRewardRoom()
    # Pause the debug input driver at the room's menu for inspection.
    with monkeypatch.context() as patch:
        patch.setattr(game_state, "drive_actions", lambda: None)
        room.enter()
    return next(cast(InputRequestAction, action) for action in game_state.action_queue.queue
                if isinstance(action, InputRequestAction))


def assert_menu(request, row):
    first, second, mixed, fourth = request.options
    combined = cast(ConcatLocalStr, mixed.name)
    names = [first.name, second.name, combined.right, fourth.name]
    assert [cast(LocalStr, name).key for name in names] == [
        "blessing." + KEYS[kind] for kind in row["types"]
    ]
    assert cast(LocalStr, combined.left).key == "blessing." + KEYS[row["drawback"]]


@pytest.mark.parametrize("row", REFERENCE["grid"])
def test_every_candidate_and_filtered_index_matches_reference(row, monkeypatch):
    calls = []
    values = iter(call[3] for call in row["calls"])

    def draw(self, start, end=None):
        lo, hi = (0, start) if end is None else (start, end)
        value = next(values)
        calls.append(["int_range", lo, hi, value])
        return value

    monkeypatch.setattr(StreamRandom, "random_int", draw)
    assert_menu(open_menu(monkeypatch), row)
    assert calls == row["calls"]


@pytest.mark.parametrize("row", REFERENCE["seeded"])
@pytest.mark.parametrize("role", ["ironclad", "silent", "defect", "watcher"])
@pytest.mark.parametrize("ascension", [0, 20])
def test_seeded_menu_and_first_card_draw_match_reference(row, role, ascension, monkeypatch):
    game_state.player = create_player(role, ascension=ascension)
    streams = current_streams()
    monkeypatch.setattr(streams, "seed", int(row["seed"]))
    before = {name: stream.export_state() for name, stream in streams.streams.items()}
    calls = []
    original = StreamRandom.random_int

    def draw(self, start, end=None):
        value = original(self, start, end)
        if self is streams.neow_rng:
            lo, hi = (0, start) if end is None else (start, end)
            calls.append(["int_range", lo, hi, value])
        return value

    monkeypatch.setattr(StreamRandom, "random_int", draw)
    request = open_menu(monkeypatch)
    assert_menu(request, row)
    assert calls == row["calls"]
    assert {name: stream.export_state() for name, stream in streams.streams.items()} == before
    state = streams.neow_rng.export_state()
    assert {key: state[key] for key in row["state"]} == row["state"]

    hp_bonus = game_state.player.max_hp // 10
    if row["types"][1] == "TEN_PERCENT_HP_BONUS":
        assert_hp_option(request.options[1].name, request.options[1].actions[0], hp_bonus)
    mixed = request.options[2]
    mixed_name = cast(ConcatLocalStr, mixed.name)
    if row["drawback"] == "TEN_PERCENT_HP_LOSS":
        assert_hp_option(mixed_name.left, mixed.actions[0], -hp_bonus)
    if row["types"][2] == "TWENTY_PERCENT_HP_BONUS":
        # A curse executes the benefit through its own wrapper, after showing the same value.
        assert mixed_name.right.kwargs["amount"] == 2 * hp_bonus
        if row["drawback"] != "CURSE":
            assert_hp_option(mixed_name.right, mixed.actions[-1], 2 * hp_bonus)

    if row["types"][0] == "THREE_CARDS":
        action = request.options[0].actions[0]
        assert isinstance(action, ChooseAddRandomCardAction)
        rarity_rolls = []
        fallback = streams.neow_rng.random_boolean

        def rarity(chance=None):
            value = fallback(chance)
            rarity_rolls.append((chance, value))
            return value

        monkeypatch.setattr(streams.neow_rng, "random_boolean", rarity)
        action.execute()
        assert rarity_rolls[0] == (0.33, row["next_card_rarity"])


def assert_hp_option(name, action, amount):
    assert isinstance(name, LocalStr)
    assert name.kwargs["amount"] == abs(amount)
    assert isinstance(action, ModifyMaxHpAction)
    assert action.amount == amount


@pytest.mark.parametrize("index", [0, 1])
def test_basic_menu_uses_no_advanced_draws(monkeypatch, index):
    player = game_state.player = create_player("silent")
    before = current_streams().neow_rng.export_state()
    game_state.run_history["reached_exordium_boss"] = False

    def select(request):
        assert [cast(LocalStr, option.name).key for option in request.options] == [
            "blessing.neow_option", "blessing.max_hp_option",
        ]
        assert_hp_option(request.options[1].name, request.options[1].actions[0], 7)
        return [index]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    room = NeoRewardRoom()
    room.enter()

    assert room.should_leave
    assert any(getattr(relic, "idstr", None) == "NeowsLament" for relic in player.relics) == (index == 0)
    assert (player.hp, player.max_hp) == ((70, 70) if index == 0 else (77, 77))
    assert current_streams().neow_rng.export_state() == before


@pytest.mark.parametrize("role", ["ironclad", "silent", "defect", "watcher"])
@pytest.mark.parametrize("ascension,policy,claimed", [
    (0, "claim_in_order", [2, 0, 1]),
    (0, "leave", []),
    (20, "leave_last", [0, 1]),
    (20, "free_slot", [0, 1, 2]),
])
def test_neow_potion_reward_items_are_drawn_before_claims(role, ascension, policy, claimed, monkeypatch):
    player = game_state.player = create_player(role, ascension=ascension)
    streams = current_streams()
    monkeypatch.setattr(streams, "seed", 0)  # Its advanced menu offers THREE_SMALL_POTIONS.
    game_state.run_history["reached_exordium_boss"] = True
    before = streams["potion"].export_state()
    reference = StreamRandom(0)
    reference.restore_state(before)
    pool = catalog()["pools"][role]
    expected = [pool[reference.random_int(len(pool) - 1)] for _ in range(3)]
    remaining = list(range(3))
    claim_order = iter(claimed)
    chosen_potions = []
    cleared_slot = False

    def select(request):
        nonlocal cleared_slot
        title = cast(LocalStr, request.title).key
        if title == "ui.choose_blessings":
            assert cast(LocalStr, request.options[1].name).key == "blessing.three_random_potions_option"
            assert streams["potion"].export_state() == before
            assert len(player.potions) == 0
            return [1]

        assert title == "ui.potion_rewards_title"
        assert streams["potion"].export_state() == reference.export_state()
        offered = request.options[:len(remaining)]
        actual = [getattr(cast(AddPotionAction, option.actions[0]).potion, "_original_potion_id")
                  for option in offered]
        assert actual == [expected[index] for index in remaining]
        full = len(player.potions) >= player.potion_limit
        assert [option.enabled for option in offered] == [not full] * len(remaining)
        leave = len(remaining)
        assert cast(LocalStr, request.options[leave].name).key == "ui.leave_potion_rewards"
        if policy == "free_slot" and full:
            assert not cleared_slot
            cleared_slot = True
            chosen_potions.pop(0)
            assert cast(LocalStr, request.options[leave + 1].name).key == "ui.discard_potion_reward_slot"
            return [leave + 1]
        index = next(claim_order, None)
        if index is None:
            return [leave]
        chosen_potions.append(expected[index])
        position = remaining.index(index)
        remaining.pop(position)
        return [position]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    room = NeoRewardRoom()
    room.enter()

    assert room.should_leave
    assert streams["potion"].export_state() == reference.export_state()
    assert [getattr(potion, "_original_potion_id") for potion in player.potions] == chosen_potions
    assert remaining == [index for index in range(3) if index not in claimed]
    assert cleared_slot == (policy == "free_slot")


@pytest.mark.parametrize("role", ["ironclad", "silent", "defect", "watcher"])
@pytest.mark.parametrize("row", [row for row in REFERENCE["seeded"] if row["types"][0] == "ONE_RANDOM_RARE_CARD"])
def test_neow_single_rare_uses_one_current_pool_draw_after_menu(role, row, monkeypatch):
    player = game_state.player = create_player(role)
    player.relics.extend([FrozenEgg(), MoltenEgg(), ToxicEgg()])
    original_deck = list(player.deck)
    streams = current_streams()
    monkeypatch.setattr(streams, "seed", int(row["seed"]))
    game_state.run_history["reached_exordium_boss"] = True
    card_before = streams["card"].export_state()
    reference = StreamRandom(int(row["seed"]))
    reference.restore_state(row["state"])
    pool = current_pools().current[(role, "RARE")]
    expected_id = pool[reference.random_int(len(pool) - 1)]
    expected = definitions()[expected_id].make_card()
    expected.upgrade()

    def select(request):
        assert_menu(request, row)
        assert streams.neow_rng.counter == 5
        assert streams["card"].export_state() == card_before
        assert list(player.deck) == original_deck
        return [0]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    room = NeoRewardRoom()
    room.enter()

    assert room.should_leave
    assert len(player.deck) == len(original_deck) + 1
    assert original_id(player.deck[-1]) == expected_id
    assert player.deck[-1].upgrade_level == expected.upgrade_level
    assert streams.neow_rng.export_state() == reference.export_state()
    assert streams["card"].export_state() == card_before


@pytest.mark.parametrize("role", ["ironclad", "silent", "defect", "watcher"])
@pytest.mark.parametrize("warded", [False, True])
@pytest.mark.parametrize("seed", [2, 11, 12, 36, 46])
def test_neow_curse_uses_ordered_pool_after_benefit_is_prepared(role, warded, seed, monkeypatch):
    player = game_state.player = create_player(role)
    ward = Omamori()
    if warded:
        player.relics.append(ward)
    original_deck = list(player.deck)
    initial_gold, initial_max_hp = player.gold, player.max_hp
    streams = current_streams()
    monkeypatch.setattr(streams, "seed", seed)
    streams["card"].seed(seed)
    game_state.run_history["reached_exordium_boss"] = True
    row = next(row for row in REFERENCE["seeded"] if int(row["seed"]) == seed)
    benefit = row["types"][2]
    assert row["drawback"] == "CURSE"
    neow_reference = StreamRandom(seed)
    neow_reference.restore_state(row["state"])
    card_reference = StreamRandom(seed)
    options = []
    if benefit in {"RANDOM_COLORLESS_2", "THREE_RARE_CARDS"}:
        colorless = benefit == "RANDOM_COLORLESS_2"
        ids = current_pools().candidates(
            ["colorless" if colorless else role], [RarityType.RARE],
            pool_kind="sorted" if colorless else "current",
        )
        source = card_reference if colorless else neow_reference
        for _ in range(3):
            neow_reference.random_boolean(0.33)
            selected = ids[source.random_int(len(ids) - 1)]
            while selected in options:
                selected = ids[source.random_int(len(ids) - 1)]
            options.append(selected)

    # CardLibrary.getCurse iterates these ten entries in this order.
    curses = ("Regret", "Injury", "Shame", "Parasite", "Normality",
              "Doubt", "Writhe", "Pain", "Decay", "Clumsy")
    curse_id = curses[card_reference.random_int(len(curses) - 1)]
    requests = []
    original_draw = streams["card"].random_int
    draw_count = 0

    def draw(start, end=None):
        nonlocal draw_count
        draw_count += 1
        if draw_count == card_reference.counter:
            if benefit == "TWO_FIFTY_GOLD":
                assert player.gold == initial_gold + 250
            elif benefit == "TWENTY_PERCENT_HP_BONUS":
                assert player.max_hp > initial_max_hp
            else:
                prompt = game_state.action_queue.queue[0]
                assert isinstance(prompt, InputRequestAction)
        return original_draw(start, end)

    def select(request):
        requests.append(request)
        if len(requests) == 1:
            assert_menu(request, row)
            assert streams.neow_rng.counter == 5 and streams["card"].counter == 0
            assert list(player.deck) == original_deck
            return [2]

        assert streams.neow_rng.export_state() == neow_reference.export_state()
        assert streams["card"].export_state() == card_reference.export_state()
        assert [original_id(card) for card in player.deck if card not in original_deck] == (
            [] if warded else [curse_id]
        )
        if benefit == "TRANSFORM_TWO_CARDS":
            offered = [cast(TransformCardAction, option.actions[0]).card for option in request.options]
            assert offered == original_deck
            return [0, 1]
        assert [original_id(option.actions[0].card) for option in request.options] == options
        return []

    monkeypatch.setattr(streams["card"], "random_int", draw)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    room = NeoRewardRoom()
    room.enter()

    assert room.should_leave and len(requests) == (2 if options or benefit == "TRANSFORM_TWO_CARDS" else 1)
    assert [original_id(card) for card in player.deck if original_id(card) in curses] == (
        [] if warded else [curse_id]
    )
    assert streams.neow_rng.export_state() == neow_reference.export_state()
    assert streams["card"].export_state() == card_reference.export_state()
    assert ward.curses_to_negate == (1 if warded else 2)
