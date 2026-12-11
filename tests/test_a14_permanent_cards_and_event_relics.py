"""A14 permanent cards and explicit event relic fallbacks."""

import pytest

from actions.card_lifecycle import AddCardAction
from actions.combat import PlayCardAction
from actions.reward import AddRelicAction
from cards.colorless.bite import Bite
from cards.colorless.injury import Injury
from cards.colorless.necronomicurse import Necronomicurse
from cards.colorless.pain import Pain
from cards.colorless.ritual_dagger import RitualDagger
from cards.ironclad.perfected_strike import PerfectedStrike
from cards.ironclad.searing_blow import SearingBlow
from cards.ironclad.strike import Strike
from enemies.act1.cultist import Cultist
from engine.card_pools import TIERS, current_pools, definitions, original_id
from engine.combat import Combat
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from events import a_note_for_yourself as note
from events.augmenter import Augmenter
from events.bonfire_spirits import BonfireSpirits
from events.forgotten_altar import ForgottenAltar
from events.golden_idol import GoldenIdolEvent
from events.nloth import Nloth
from events.vampires import Vampires
from localization import resolve_text
from relics.global_relics.boss import PandorasBox
from relics.global_relics.common import Anchor, BloodVial, Omamori, Vajra
from relics.global_relics.event import (
    BloodyIdol, Enchiridion, GoldenIdol, MutagenicStrength, Necronomicon, NilrysCodex, NlothGift, SpiritPoop,
)
from relics.global_relics.shop import DollysMirror
from relics.global_relics.special import Circlet
from relics.global_relics.uncommon import MoltenEgg
from tests.test_designer_joust_protocol import choose, next_menu, open_event
from tests.test_event_relic_rewards import read_to_last_page
from utils.types import PilePosType


def obtain(relic):
    game_state.add_action(AddRelicAction(relic))
    assert game_state.drive_actions() is None


def test_mirror_adds_independent_unbottled_permanent_copy_with_current_stats():
    player = game_state.player
    card = RitualDagger()
    card.upgrade()
    card._damage += 8
    card.bottled = True
    player.deck = [card]
    game_state.add_action(AddRelicAction(DollysMirror()))
    choose(0)
    assert game_state.drive_actions() is None
    original, duplicate = player.deck
    assert original is card and duplicate is not card
    assert duplicate.upgrade_level == 1 and duplicate._damage == card._damage
    assert not duplicate.bottled and card.bottled
    assert getattr(duplicate, "origin_card", None) is None
    assert player.card_manager.get_pile("hand") == []


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("fatal,minion", [(True, False), (True, True), (False, False)])
def test_ritual_dagger_growth_updates_only_matching_origin(upgraded, fatal, minion, monkeypatch):
    player = game_state.player
    player.relics.clear()
    player.base_draw_count = 0
    first = RitualDagger()
    second = RitualDagger()
    if upgraded:
        first.upgrade()
    player.deck = [first, second]
    enemy = Cultist()
    enemy.hp = 1 if fatal else 30
    enemy.is_minion = minion
    combat = Combat([enemy])
    combat._init_combat()
    assert game_state.drive_actions() is None
    cm = player.card_manager
    played = next(card for card in cm.get_pile("draw_pile") if getattr(card, "origin_card", None) is first)
    sibling = played.copy()
    cm.add_to_pile(sibling, "discard_pile", PilePosType.TOP)
    cm.move_to(played, "hand", src="draw_pile")
    monkeypatch.setattr(game_state, "_resolve_debug_selection", lambda request: [0])
    game_state.add_action(PlayCardAction(played, is_auto=True))
    assert game_state.drive_actions() is None
    assert (enemy.hp == 0) is fatal
    amount = 15 + ((5 if upgraded else 3) if fatal and not minion else 0)
    assert first._damage == played._damage == sibling._damage == amount
    assert second._damage == 15

    Combat([Cultist()])._init_combat()
    assert game_state.drive_actions() is None
    assert {id(getattr(card, "origin_card")): card._damage for card in cm.get_pile("draw_pile")} == {
        id(first): amount, id(second): 15,
    }


@pytest.mark.parametrize("claim", [False, True])
@pytest.mark.parametrize("guarded", [False, True])
def test_cursed_tome_necronomicon_obtain_uses_permanent_curse_protocol(claim, guarded):
    player = game_state.player
    player.hp = 60
    player.relics = [Enchiridion(), NilrysCodex()]
    guard = Omamori()
    if guarded:
        obtain(guard)
    room = read_to_last_page()
    choose(0)
    assert not any(isinstance(card, Necronomicurse) for card in player.deck)
    choose(0 if claim else 1)
    assert game_state.drive_actions() is None and room.should_leave
    assert any(isinstance(relic, Necronomicon) for relic in player.relics) is claim
    assert sum(isinstance(card, Necronomicurse) for card in player.deck) == int(claim and not guarded)
    assert guard.curses_to_negate == 2 - int(claim and guarded)


def make_starters():
    return [definitions()[f"{kind}_{color}"].make_card()
            for color in "RGBP" for kind in ("Strike", "Defend")]


@pytest.mark.parametrize("eligible", [False, True])
def test_pandoras_box_replaces_cross_color_starters_from_source_pool(eligible):
    player = game_state.player
    keep = PerfectedStrike()
    starters = make_starters() if eligible else []
    player.deck = [*starters, keep]
    ids = [card_id for tier in TIERS for card_id in current_pools().source[(player.namespace, tier)]]
    streams = game_state.random_streams
    reference = StreamRandom(0)
    reference.restore_state(streams["card_random"].export_state())
    expected = [reference.choice(ids) for _ in starters]
    misc = streams["misc"].export_state()

    obtain(PandorasBox())

    assert player.deck[0] is keep
    assert all(old not in player.deck for old in starters)
    assert list(map(original_id, player.deck[1:])) == expected
    assert streams["card_random"].export_state() == reference.export_state()
    assert streams["misc"].export_state() == misc


@pytest.mark.parametrize("blood_vial,accept", [(True, True), (False, True), (False, False)])
def test_vampires_replace_only_starter_strikes_across_colors(blood_vial, accept):
    player = game_state.player
    player.max_hp = player.hp = 80
    starters = make_starters()
    keep = PerfectedStrike()
    deck = [*starters, Strike(), Strike(), keep]
    player.deck = list(deck)
    if blood_vial:
        obtain(BloodVial())
    room = open_event(Vampires())
    choose(0 if accept else 1)
    assert game_state.drive_actions() is None and room.should_leave
    if accept:
        assert player.deck[:5] == [*starters[1::2], keep]
        assert len(player.deck) == 10 and all(isinstance(card, Bite) for card in player.deck[5:])
    else:
        assert player.deck == deck
    assert not any(isinstance(relic, BloodVial) for relic in player.relics)
    assert player.max_hp == (56 if accept and not blood_vial else 80)


@pytest.mark.parametrize("level", [0, 1, 2])
@pytest.mark.parametrize("through_note", [False, True])
def test_molten_egg_only_upgrades_unupgraded_searing_blow(level, through_note, monkeypatch, tmp_path):
    player = game_state.player
    obtain(MoltenEgg())
    card = SearingBlow()
    for _ in range(level):
        card.upgrade()
    if through_note:
        monkeypatch.setattr(note, "STORAGE_FILE", tmp_path / "note.json")
        note._save_stored_card(note._card_to_dict(card))
        player.deck = [Strike()]
        room = open_event(note.ANoteForYourself())
        choose(0)
        choose(0)
        assert game_state.drive_actions() is None and room.should_leave
    else:
        game_state.add_action(AddCardAction(card, dest_pile="deck"))
        assert game_state.drive_actions() is None
    received = player.deck[-1]
    assert isinstance(received, SearingBlow) and received.upgrade_level == max(1, level)


@pytest.mark.parametrize("factory,relic_factory,index", [
    (Augmenter, MutagenicStrength, 2), (BonfireSpirits, SpiritPoop, 0), (GoldenIdolEvent, GoldenIdol, 0),
])
@pytest.mark.parametrize("owned", [False, True])
def test_event_unique_relic_fallback_preserves_offering_and_trap(factory, relic_factory, index, owned):
    player = game_state.player
    player.relics.clear()
    original = relic_factory()
    circlet = Circlet()
    if owned:
        obtain(original)
        obtain(circlet)
    pain = Pain()
    player.deck = [pain]
    room = open_event(factory())
    menu = next_menu()
    expected = circlet if owned else original
    assert resolve_text(expected.local("name")) in resolve_text(menu.options[index].detail)
    choose(index)
    if factory is GoldenIdolEvent:
        choose(0)
    assert game_state.drive_actions() is None and room.should_leave
    assert sum(isinstance(relic, relic_factory) for relic in player.relics) == 1
    assert circlet.counter == (2 if owned else 1)
    if factory is GoldenIdolEvent:
        assert sum(isinstance(card, Injury) for card in player.deck) == 1
    if factory is BonfireSpirits:
        assert player.deck == []


@pytest.mark.parametrize("owned", [False, True])
def test_forgotten_altar_preserves_offering_on_fallback_and_replaces_at_same_index_otherwise(owned):
    player = game_state.player
    player.relics.clear()
    first, offered, last = Anchor(), GoldenIdol(), Vajra()
    for relic in (first, offered, last):
        obtain(relic)
    old_bloody = BloodyIdol()
    if owned:
        obtain(old_bloody)
    room = open_event(ForgottenAltar())
    choose(0)
    assert game_state.drive_actions() is None and room.should_leave
    assert player.relics[0] is first and player.relics[2] is last
    if owned:
        assert player.relics[:4] == [first, offered, last, old_bloody]
        assert isinstance(player.relics[-1], Circlet) and len(player.relics) == 5
    else:
        assert offered not in player.relics and len(player.relics) == 3
        assert isinstance(player.relics[1], BloodyIdol)


@pytest.mark.parametrize("owned,trade", [(False, True), (True, True), (True, False)])
def test_nloth_only_consumes_selected_relic_on_first_trade(owned, trade):
    player = game_state.player
    player.relics.clear()
    obtain(Anchor())
    obtain(Vajra())
    if owned:
        obtain(NlothGift())
    held = list(player.relics)
    event = Nloth()
    index = next(i for i, relic in enumerate(event.offered_relics) if not isinstance(relic, NlothGift))
    offered = event.offered_relics[index]
    room = open_event(event)
    choose(index if trade else 2)
    assert game_state.drive_actions() is None and room.should_leave
    if not trade:
        assert player.relics == held
    elif owned:
        assert player.relics[:-1] == held and isinstance(player.relics[-1], Circlet)
    else:
        assert offered not in player.relics and isinstance(player.relics[-1], NlothGift)
