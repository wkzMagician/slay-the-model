"""Sensory Stone prepares its reward groups before HP loss and claims."""
from typing import cast

import pytest

from actions.card import AddCardAction
from actions.combat import LoseHPAction, ModifyMaxHpAction
from engine.card_pools import current_pools, definitions, original_id
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from events.sensory_stone import SensoryStone
from localization import LocalStr
from relics.global_relics.boss import BustedCrown
from relics.global_relics.shop import PrismaticShard
from relics.global_relics.uncommon import FrozenEgg, MoltenEgg, QuestionCard, SingingBowl, ToxicEgg
from rooms.event import EventRoom
from tests.test_combat_utils import create_test_helper
from utils.result_types import GameTerminalState
from utils.types import RarityType


def prepare(seed, hp=40):
    helper = create_test_helper()
    player = helper.create_player(hp=hp, max_hp=80)
    game_state.config.auto_select = False
    game_state.random_streams["card"].seed(seed)
    game_state.card_rarity_offset = -11
    return player


def reference_groups(seed, count, size):
    rng = StreamRandom(seed)
    pool = current_pools()
    tiers = {
        rarity: sorted(pool.candidates(["colorless"], [rarity], pool_kind="current"))
        for rarity in (RarityType.RARE, RarityType.UNCOMMON)
    }
    groups = []
    offset = -11
    for _ in range(count):
        row = []
        for _ in range(size):
            rarity = RarityType.RARE if rng.random_boolean(0.3) else RarityType.UNCOMMON
            if rarity is RarityType.RARE:
                offset = 5
            ids = tiers[rarity]
            result = ids[rng.random_int(len(ids) - 1)]
            while result in row:
                result = ids[rng.random_int(len(ids) - 1)]
            row.append(result)
        groups.append(row)
    return groups, rng, offset


def enter():
    room = EventRoom()
    room.selected_event = SensoryStone()
    game_state.current_room = room
    room.enter()
    return room


@pytest.mark.parametrize("count", [1, 2, 3])
@pytest.mark.parametrize(("relic_types", "size"), [
    ((), 3), ((QuestionCard,), 4), ((BustedCrown,), 1), ((BustedCrown, QuestionCard), 2),
])
@pytest.mark.parametrize("seed", range(6))
def test_sensory_stone_prepares_all_candidates_then_claims_in_any_order(count, relic_types, size, seed, monkeypatch):
    player = prepare(seed)
    player.relics.extend(relic_type() for relic_type in relic_types)
    player.relics.extend([PrismaticShard(), MoltenEgg(), ToxicEgg(), FrozenEgg()])
    groups, rng, offset = reference_groups(seed, count, size)
    streams = game_state.random_streams
    before_random = streams["card_random"].export_state()
    deck = list(player.deck)
    remaining = list(range(count))
    chosen = []
    hp_loss = 5 * (count - 1)
    original_loss = LoseHPAction.execute

    def lose(action):
        assert streams["card"].export_state() == rng.export_state()
        assert game_state.card_rarity_offset == offset
        assert player.hp == 40 and list(player.deck) == deck
        original_loss(action)

    def choose(request):
        key = cast(LocalStr, request.title).key
        if key == "events.sensory_stone.title":
            assert streams["card"].counter == 0
            return [count - 1]

        assert streams["card"].export_state() == rng.export_state()
        assert player.hp == 40 - hp_loss
        if key == "events.sensory_stone.rewards_title":
            assert len(request.options) == len(remaining) + 1
            return [len(remaining) - 1]

        expected = groups[remaining.pop()]
        cards = [cast(AddCardAction, option.actions[0]).card for option in request.options]
        assert [original_id(card) for card in cards] == expected
        for card, card_id in zip(cards, expected, strict=True):
            preview = definitions()[card_id].make_card()
            preview.upgrade()
            assert card.upgrade_level == preview.upgrade_level
        chosen.append(cards[0])
        return [0]

    monkeypatch.setattr(LoseHPAction, "execute", lose)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    room = enter()
    assert game_state.drive_actions() is None
    assert room.should_leave
    assert list(player.deck) == deck + chosen and len(chosen) == count
    assert not player.card_manager.get_pile("hand")
    assert streams["card"].random_long() == rng.random_long()
    assert streams["card_random"].export_state() == before_random


def test_sensory_stone_can_reopen_a_reward_then_use_bowl_and_abandon_the_rest(monkeypatch):
    player = prepare(7)
    player.relics.append(SingingBowl())
    groups, rng, _ = reference_groups(7, 3, 3)
    steps = iter([[2], [1], [], [1], [3], [2]])
    opened = []

    def choose(request):
        if cast(LocalStr, request.title).key == "ui.choose_random_card_to_add":
            cards = [cast(AddCardAction, option.actions[0]).card for option in request.options[:-1]]
            assert [original_id(card) for card in cards] == groups[1]
            assert isinstance(request.options[-1].actions[0], ModifyMaxHpAction)
            opened.append(cards)
        return next(steps)

    deck = list(player.deck)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    room = enter()
    assert game_state.drive_actions() is None and room.should_leave
    assert len(opened) == 2 and opened[0] == opened[1]
    assert (player.hp, player.max_hp) == (32, 82)
    assert list(player.deck) == deck
    assert game_state.random_streams["card"].export_state() == rng.export_state()


@pytest.mark.parametrize("count,hp", [(2, 5), (3, 10)])
def test_sensory_stone_lethal_payment_still_generates_rewards_without_offering_them(count, hp, monkeypatch):
    player = prepare(4, hp)
    _, rng, offset = reference_groups(4, count, 3)
    deck = list(player.deck)

    def choose(request):
        assert cast(LocalStr, request.title).key == "events.sensory_stone.title"
        return [count - 1]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    enter()
    assert game_state.drive_actions() == GameTerminalState.GAME_LOSE
    assert player.is_dead() and list(player.deck) == deck
    assert game_state.random_streams["card"].export_state() == rng.export_state()
    assert game_state.card_rarity_offset == offset
