"""A03 regressions for native generation, catalog metadata and relic acquisition."""
import json
from pathlib import Path
from typing import cast

import pytest

from actions.card_lifecycle import DrawCardsAction
from actions.display import InputRequestAction
from actions.reward import AddRelicAction, AddRelicByNameAction
from actions.watcher import ScryAction
from cards.colorless.chrysalis import Chrysalis
from cards.colorless.discovery import Discovery
from cards.colorless.jack_of_all_trades import JackOfAllTrades
from cards.colorless.metamorphosis import Metamorphosis
from cards.colorless.transmutation import Transmutation
from cards.defect.white_noise import WhiteNoise
from cards.ironclad.bash import Bash
from cards.ironclad.defend import Defend
from cards.ironclad.infernal_blade import InfernalBlade
from cards.ironclad.strike import Strike
from cards.silent.distraction import Distraction
from cards.watcher.foreign_influence import ForeignInfluence
from engine.card_pools import current_pools, definitions, original_id
from engine.game_state import game_state
from engine.random_streams import StreamRandom, get_rng
from events.the_library import TheLibrary
from powers.definitions.creative_ai import CreativeAIPower
from powers.definitions.hello_world import HelloWorldPower
from powers.definitions.magnetism import MagnetismPower
from relics.base import Relic
from relics.global_relics.common import PotionBelt
from relics.global_relics.shop import PotionBeltShop, StrikeDummy as LegacyStrikeDummy
from relics.global_relics.uncommon import StrikeDummy
from relics.pools import make_relic
from tests.test_a01_permanent_cards import enter_event
from tests.test_combat_choice_protocols import play, prepare
from utils.dynamic_values import resolve_card_damage
from utils.registry import get_registered, list_registered
from utils.types import CardType, RarityType


REFERENCE = {
    row["id"]: row
    for row in json.loads((Path(__file__).parent / "fixtures/special_card_catalog.json").read_text(encoding="utf8"))
}
COLORS = {"ironclad": "RED", "silent": "GREEN", "defect": "BLUE", "watcher": "PURPLE"}
TIERS = {"COMMON", "UNCOMMON", "RARE"}


def pool(color=None, type_=None, tiers=TIERS, *, exclude_healing=True):
    return {
        id_ for id_, row in REFERENCE.items()
        if (color is None or row["color"] == color)
        and (type_ is None or row["type"] == type_)
        and row["rarity"] in tiers and row["type"] not in {"STATUS", "CURSE"}
        and (not exclude_healing or not row["healing"])
    }


def trace_choices(monkeypatch, domain):
    rng = cast(StreamRandom, get_rng(domain))
    actual_choice = rng.choice
    choices = []

    def choice(candidates):
        options = tuple(candidates)
        selected = actual_choice(candidates)
        choices.append((options, selected))
        return selected

    monkeypatch.setattr(rng, "choice", choice)
    return choices


@pytest.mark.parametrize("card_class,type_", [(InfernalBlade, "ATTACK"), (Distraction, "SKILL")])
@pytest.mark.parametrize("role", COLORS)
@pytest.mark.parametrize("upgraded,hand_count", [(False, 0), (True, 10)])
def test_direct_combat_generation_draws_once_and_never_offers_a_menu(
    monkeypatch, card_class, type_, role, upgraded, hand_count
):
    player, combat = prepare(role)
    source = card_class()
    if upgraded:
        source.upgrade()
    player.card_manager.piles["hand"] = [source, *[Defend() for _ in range(hand_count)]]
    choices = trace_choices(monkeypatch, "card_random")

    def unexpected_menu(request):
        pytest.fail(f"Direct generation opened a menu: {request.title}")

    monkeypatch.setattr(game_state, "_resolve_debug_selection", unexpected_menu)
    play(source)
    assert len(choices) == 1
    options, selected = choices[0]
    assert set(options) == pool(COLORS[role], type_)
    pile = "discard_pile" if hand_count == 10 else "hand"
    generated = player.card_manager.get_pile(pile)[-1]
    assert original_id(generated) == selected and generated.card_type.name == type_
    assert generated.cost == (0 if generated._cost >= 0 else generated._cost)
    assert player.card_manager.get_card_location(source) == "exhaust_pile"
    assert player.energy == (10 if upgraded else 9)

    combat._start_player_turn()
    game_state.drive_actions()
    assert generated.cost_until_end_of_turn is None
    assert generated.cost == generated._cost


def test_upgraded_discovery_can_be_drawn_again():
    player, _ = prepare()
    source = Discovery()
    source.upgrade()
    player.card_manager.piles["hand"] = [source]
    play(source)
    assert player.card_manager.get_pile("discard_pile") == [source]
    game_state.add_action(DrawCardsAction(count=1))
    game_state.drive_actions()
    assert source in player.card_manager.get_pile("hand")


@pytest.mark.parametrize("card_class,color,type_", [
    (Chrysalis, "active", "SKILL"),
    (Metamorphosis, "active", "ATTACK"),
    (Discovery, "active", None),
    (WhiteNoise, "active", "POWER"),
    (JackOfAllTrades, "COLORLESS", None),
    (Transmutation, "COLORLESS", None),
])
@pytest.mark.parametrize("role", COLORS)
def test_native_card_producers_use_only_their_original_combat_pool(monkeypatch, card_class, color, type_, role):
    player, _ = prepare(role)
    player.energy = 3
    source = card_class()
    player.card_manager.piles["hand"] = [source]
    draws = trace_choices(monkeypatch, "card_random")
    play(source)
    expected = pool(COLORS[role] if color == "active" else color, type_)
    # The draw-pile producers use the same stream for card selection and insertion.
    card_draws = [candidates for candidates, _ in draws if isinstance(candidates[0], str)]
    assert card_draws and all(set(candidates) == expected for candidates in card_draws)


@pytest.mark.parametrize("power_class,color,type_,tiers", [
    (CreativeAIPower, "BLUE", "POWER", TIERS),
    (HelloWorldPower, "BLUE", None, {"COMMON"}),
    (MagnetismPower, "COLORLESS", None, TIERS),
])
def test_turn_start_effects_use_their_own_generation_pool(monkeypatch, power_class, color, type_, tiers):
    player, combat = prepare("defect")
    player.add_power(power_class(amount=1, owner=player))
    draws = trace_choices(monkeypatch, "card_random")
    combat._start_player_turn()
    game_state.drive_actions()
    assert len(draws) == 1
    expect = pool(color, type_, tiers, exclude_healing=power_class is not HelloWorldPower)
    assert set(draws[0][0]) == expect
    assert original_id(player.card_manager.get_pile("hand")[-1]) == draws[0][1]


def test_foreign_influence_uses_unrestricted_color_but_typed_legal_tiers(monkeypatch):
    player, _ = prepare("watcher")
    source = ForeignInfluence()
    player.card_manager.piles["hand"] = [source]
    choices = trace_choices(monkeypatch, "card")
    play(source)
    assert len(choices) >= 3
    for candidates, _ in choices:
        tier = REFERENCE[candidates[0]]["rarity"]
        assert set(candidates) == pool(type_="ATTACK", tiers={tier})


@pytest.mark.parametrize("role", COLORS)
@pytest.mark.parametrize("ascension", [0, 20])
@pytest.mark.parametrize("offset", [-40, 5])
def test_library_reading_ignores_combat_reward_relics_and_keeps_offset(monkeypatch, role, ascension, offset):
    player = game_state.player
    player.namespace = role
    player.relics = [make_relic("PrismaticShard"), make_relic("SingingBowl")]
    game_state.ascension = ascension
    game_state.card_rarity_offset = offset
    before_hp, deck_before = player.max_hp, list(player.deck)
    requests = enter_event(monkeypatch, TheLibrary(), [0], [0])
    menu = requests[-1]
    cards = [option.actions[0].card for option in menu.options]
    ids = [original_id(card) for card in cards]
    assert menu.must_select and menu.max_select == 1
    assert len(ids) == len(set(ids)) == 20
    assert {REFERENCE[id_]["color"] for id_ in ids} == {COLORS[role]}
    assert len(player.deck) == len(deck_before) + 1
    assert cards[0] in player.deck
    assert player.max_hp == before_hp and game_state.card_rarity_offset == offset


@pytest.mark.parametrize("class_name,expected", [
    ("Bane", "COMMON"), ("HeelHook", "UNCOMMON"), ("SneakyStrike", "COMMON"),
    ("EndlessAgony", "UNCOMMON"), ("EscapePlan", "UNCOMMON"), ("Unload", "RARE"),
    ("SteamBarrier", "COMMON"), ("ReinforcedBody", "UNCOMMON"), ("Slimed", "COMMON"),
])
def test_class_rarity_and_candidate_registration_agree(class_name, expected):
    row = next(row for row in definitions().values() if row.cls == class_name)
    card = row.make_card()
    assert card.rarity is RarityType[expected]
    assert REFERENCE[row.id]["rarity"] == expected
    if class_name == "Slimed":
        assert card.card_type is CardType.STATUS
        assert row.id not in current_pools().candidates(["colorless"], pool_kind="combat")
    else:
        candidates = current_pools().candidates([row.namespace], [RarityType[expected]], pool_kind="current")
        assert row.id in candidates


def test_strike_dummy_resolves_one_uncommon_relic_and_matches_tagged_ids():
    player, _ = prepare("ironclad")
    item = make_relic("StrikeDummy")
    assert type(item) is get_registered("relic", "StrikeDummy") is StrikeDummy is LegacyStrikeDummy
    assert item.rarity is RarityType.UNCOMMON
    AddRelicAction(item).execute()
    assert len(player.relics) == 1
    assert resolve_card_damage(Strike()) == 9
    for id_ in ("Pommel Strike", "Underhanded Strike", "Swift Strike", "WindmillStrike", "Meteor Strike"):
        card = definitions()[id_].make_card()
        assert item.modify_damage_dealt(7, card=card) == 10
    assert item.modify_damage_dealt(7, card=Bash()) == 7


def test_potion_belt_legacy_name_cannot_be_obtained_as_a_second_relic():
    player, _ = prepare()
    assert "PotionBeltShop" not in list_registered("relic")
    assert PotionBeltShop is PotionBelt
    original_limit = player.potion_limit
    AddRelicByNameAction("PotionBeltShop").execute()
    AddRelicAction(make_relic("PotionBelt")).execute()
    assert len(player.relics) == 1
    item = player.relics[0]
    assert isinstance(item, Relic)
    assert type(item) is PotionBelt
    assert item.idstr == "PotionBelt"
    assert player.potion_limit == original_limit + 2


def test_golden_eye_is_rare_and_still_adds_two_scry_choices():
    player, _ = prepare("watcher")
    pools = game_state.relic_pools
    pools.initialize("RARE")
    pools.initialize("SHOP")
    assert "GoldenEye" in (pools.remaining["RARE"] or [])
    assert "GoldenEye" not in (pools.remaining["SHOP"] or [])
    item = make_relic("GoldenEye")
    assert item.rarity is RarityType.RARE
    AddRelicAction(item).execute()
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(4)]
    ScryAction(1).execute()
    menu = game_state.action_queue.queue[-1]
    assert isinstance(menu, InputRequestAction)
    assert len(cast(InputRequestAction, menu).options) == 3
