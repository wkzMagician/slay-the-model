"""Cursed Tome and Big Fish reward acquisition and random-pool boundaries."""
import pytest

from cards.colorless.regret import Regret
from cards.ironclad.anger import Anger
from cards.ironclad.inflame import Inflame
from cards.ironclad.shrug_it_off import ShrugItOff
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from events.big_fish import BigFishEvent
from events.cursed_tome import CursedTome
from localization import resolve_text
from potions.global_potions import FairyInABottle
from relics.global_relics.event import Enchiridion, Necronomicon, NilrysCodex
from relics.global_relics.special import Circlet
from tests.test_designer_joust_protocol import choose, next_menu, open_event
from utils.result_types import GameTerminalState


BOOKS = (Necronomicon, Enchiridion, NilrysCodex)


def read_to_last_page():
    room = open_event(CursedTome())
    for _ in range(3):
        choose(0)
    next_menu()
    return room


@pytest.mark.parametrize("ascension", [0, 15])
@pytest.mark.parametrize("owned", range(8))
@pytest.mark.parametrize("claim", [False, True])
def test_cursed_tome_draws_once_after_payment_and_requests_claim(ascension, owned, claim):
    game_state.ascension = ascension
    player = game_state.player
    hp_before = player.hp
    player.relics = [book() for index, book in enumerate(BOOKS) if owned & (1 << index)]
    held = player.relics.copy()
    owned_ids = {getattr(relic, "idstr") for relic in held}
    game_state.obtained_relics = set(owned_ids)
    game_state.boss_relic_pool.remaining = ["CoffeeDripper", "Sozu"]
    rng = game_state.random_streams["misc"]
    rng.seed(523)
    reference = StreamRandom(523)
    candidates = [book for index, book in enumerate(BOOKS) if not owned & (1 << index)] or [Circlet]
    expected = candidates[reference.random_int(len(candidates) - 1)]()
    relic_state = game_state.random_streams["relic"].export_state()
    boss_rng = game_state.boss_relic_pool.rng
    boss_state = (boss_rng.state, boss_rng.draws)

    room = read_to_last_page()
    assert player.hp == hp_before - 6 and rng.counter == 0
    choose(0)
    menu = next_menu()
    assert player.hp == hp_before - (21 if ascension == 15 else 16)
    assert player.relics == held
    assert game_state.obtained_relics == owned_ids
    assert not room.should_leave
    assert resolve_text(expected.local("name")) in resolve_text(menu.options[0].name)
    assert rng.export_state() == reference.export_state()

    settlement = choose(0 if claim else 1)
    assert game_state.drive_actions() is None
    for action in settlement:
        action.execute()
    assert game_state.drive_actions() is None
    assert player.relics[:len(held)] == held
    assert [getattr(relic, "idstr") for relic in player.relics[len(held):]] == ([expected.idstr] if claim else [])
    assert room.should_leave
    assert game_state.boss_relic_pool.remaining == ["CoffeeDripper", "Sozu"]
    assert (boss_rng.state, boss_rng.draws) == boss_state
    assert game_state.random_streams["relic"].export_state() == relic_state
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("read", [False, True])
def test_cursed_tome_stop_or_initial_leave_never_rolls(read):
    player = game_state.player
    hp = player.hp
    before = game_state.random_streams["misc"].export_state()
    room = read_to_last_page() if read else open_event(CursedTome())
    choose(1)
    game_state.drive_actions()
    assert room.should_leave and player.hp == hp - (9 if read else 0)
    assert game_state.random_streams["misc"].export_state() == before


@pytest.mark.parametrize("revive", [False, True])
def test_cursed_tome_lethal_payment_resolves_before_book_menu(revive):
    player = game_state.player
    player.hp = 16
    if revive:
        player.potions.append(FairyInABottle())
    rng = game_state.random_streams["misc"]
    read_to_last_page()
    choose(0)
    if revive:
        assert len(next_menu().options) == 2
        assert not player.is_dead() and not player.potions
        assert rng.counter == 1
        choose(1)
        assert game_state.drive_actions() is None
    else:
        assert game_state.drive_actions() == GameTerminalState.GAME_LOSE
        assert game_state.pending_input_request is None
        assert player.is_dead() and rng.counter == 0


@pytest.mark.parametrize(
    "tier,excluded,next_id,tail",
    [
        ("COMMON", "Whetstone", "Anchor", "Vajra"),
        ("UNCOMMON", "BottledFlame", "Anchor", "Vajra"),
        ("UNCOMMON", "BottledLightning", "Anchor", "Vajra"),
        ("UNCOMMON", "BottledTornado", "Anchor", "Vajra"),
    ],
)
def test_big_fish_rejects_screened_relics_then_restarts_at_front(tier, excluded, next_id, tail):
    player = game_state.player
    player.relics = []
    player.deck = [Anger(), ShrugItOff(), Inflame()]
    rng = game_state.random_streams["relic"]
    seed = next(seed for seed in range(100)
                if (StreamRandom(seed).random_int(99) < 50) == (tier == "COMMON")
                and StreamRandom(seed).random_int(99) < 83)
    rng.seed(seed)
    reference = StreamRandom(seed)
    reference.random_int(0, 99)
    pools = game_state.relic_pools
    pools.remaining[tier] = [excluded, next_id, tail]

    room = open_event(BigFishEvent())
    next_menu()
    assert rng.counter == 0
    choose(2)
    assert game_state.drive_actions() is None
    assert room.should_leave
    assert [getattr(relic, "idstr") for relic in player.relics] == [next_id]
    assert pools.remaining[tier] == [tail]
    assert any(isinstance(card, Regret) for card in player.deck)
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("fallback", ["Calipers", "Circlet"])
def test_big_fish_continues_through_exhausted_tiers(fallback):
    game_state.player.relics = []
    rng = game_state.random_streams["relic"]
    seed = next(seed for seed in range(100) if StreamRandom(seed).random_int(99) < 50)
    rng.seed(seed)
    pools = game_state.relic_pools
    pools.remaining.update(COMMON=["Whetstone"], UNCOMMON=[], RARE=["Calipers"] if fallback == "Calipers" else [])
    room = open_event(BigFishEvent())
    choose(2)
    assert game_state.drive_actions() is None
    assert room.should_leave and rng.counter == 1
    assert [getattr(relic, "idstr") for relic in game_state.player.relics] == [fallback]
    assert pools.remaining["COMMON"] == pools.remaining["UNCOMMON"] == pools.remaining["RARE"] == []


@pytest.mark.parametrize("option", [0, 1])
def test_big_fish_food_options_skip_all_relic_rolls(option):
    rng = game_state.random_streams["relic"]
    before = rng.export_state()
    room = open_event(BigFishEvent())
    choose(option)
    assert game_state.drive_actions() is None
    assert room.should_leave and rng.export_state() == before
