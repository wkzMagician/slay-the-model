"""A08 card attributes through normal upgrades, targeting and combat."""

from typing import cast

import pytest

from actions.display import InputRequestAction
from cards.colorless.blind import Blind
from cards.colorless.expunger import Expunger
from cards.colorless.flash_of_steel import FlashOfSteel
from cards.colorless.omega import Omega
from cards.colorless.shiv import Shiv
from cards.colorless.smite import Smite
from cards.colorless.trip import Trip
from cards.defect.reprogram import Reprogram
from cards.ironclad.armaments import Armaments
from cards.ironclad.defend import Defend
from cards.ironclad.strike import Strike
from cards.ironclad.sword_boomerang import SwordBoomerang
from cards.silent.backstab import Backstab
from cards.silent.infinite_blades import InfiniteBlades
from cards.silent.neutralize import Neutralize
from cards.watcher.battle_hymn import BattleHymn
from cards.watcher.conjure_blade import ConjureBlade
from cards.watcher.eruption import Eruption
from cards.watcher.establishment import Establishment
from cards.watcher.just_lucky import JustLucky
from cards.watcher.master_reality import MasterReality
from cards.watcher.tantrum import Tantrum
from cards.watcher.wave_of_the_hand import WaveOfTheHand
from enemies.act1.cultist import Cultist
from engine.game_state import game_state
from engine.messages import CardExhaustedMessage, CardPlayedMessage, DamageResolvedMessage, ScryMessage
from powers.definitions.artifact import ArtifactPower
from tests.test_a04_power_lifecycle import end_round, stacks, start_turn
from tests.test_a05_block_and_cleanup import observe_messages, play_from_empty_hand
from tests.test_combat_choice_protocols import play, prepare
from tests.test_opening_draw_protocol import first_decision, prepare as prepare_opening
from utils.types import CardType, TargetType


@pytest.mark.parametrize("card_type,damage,cost,hits", [
    (SwordBoomerang, (3, 3), (1, 1), (3, 4)),
    (Neutralize, (3, 4), (0, 0), (1, 1)),
    (Eruption, (9, 9), (2, 1), (1, 1)),
    (Tantrum, (3, 3), (1, 1), (3, 4)),
    (FlashOfSteel, (3, 6), (0, 0), (1, 1)),
])
@pytest.mark.parametrize("upgraded", [False, True])
def test_attack_attributes_and_resolved_hits(card_type, damage, cost, hits, upgraded, monkeypatch):
    player, _ = prepare()
    drawn = Defend()
    player.card_manager.piles["draw_pile"] = [drawn]
    card = card_type()
    if upgraded:
        assert card.upgrade()
    messages = observe_messages(monkeypatch)
    energy = player.energy
    assert (card.damage, card.cost, card.attack_times) == (damage[upgraded], cost[upgraded], hits[upgraded])
    play_from_empty_hand(card)
    assert player.energy == energy - cost[upgraded]
    assert [m.hp_lost for m in messages if isinstance(m, DamageResolvedMessage) and m.card is card] == [
        damage[upgraded]
    ] * hits[upgraded]
    if card_type is FlashOfSteel:
        assert player.card_manager.get_card_location(drawn) == "hand"


@pytest.mark.parametrize("upgraded", [False, True])
def test_armaments_keeps_block_and_expands_upgrade_selection(upgraded):
    player, _ = prepare()
    card, first, second = Armaments(), Strike(), Defend()
    if upgraded:
        assert card.upgrade()
    player.card_manager.piles["hand"] = [card, first, second]
    assert card.block == 5
    play(card)
    assert player.block == 5
    assert (first.upgrade_level, second.upgrade_level) == (1, int(upgraded))


@pytest.mark.parametrize("upgraded", [False, True])
def test_reprogram_costs_one_and_applies_stats(upgraded):
    player, _ = prepare("defect")
    card = Reprogram()
    if upgraded:
        assert card.upgrade()
    assert card.cost == 1
    play_from_empty_hand(card)
    assert player.energy == 9
    assert (stacks(player, "Focus"), stacks(player, "Strength"), stacks(player, "Dexterity")) == (
        -1 - upgraded, 1 + upgraded, 1 + upgraded,
    )


@pytest.mark.parametrize("upgraded", [False, True])
def test_just_lucky_scry_count_matches_card_description(upgraded, monkeypatch):
    player, _ = prepare("watcher")
    card = JustLucky()
    if upgraded:
        assert card.upgrade()
    player.card_manager.piles["draw_pile"] = [Defend(), Strike(), Defend()]
    messages = observe_messages(monkeypatch)
    assert card.get_magic_value("scry") == 1 + upgraded
    assert f"Scry {1 + upgraded}." in card.description.resolve()
    play_from_empty_hand(card)
    assert [m.count for m in messages if isinstance(m, ScryMessage)] == [1 + upgraded]


@pytest.mark.parametrize("upgraded", [False, True])
def test_master_reality_cost_and_generated_expunger_hits(upgraded, monkeypatch):
    player, _ = prepare("watcher")
    reality = MasterReality()
    assert reality.cost == 1
    if upgraded:
        assert reality.upgrade()
        assert reality.cost == 0
        play_from_empty_hand(reality)
        assert player.energy == 10
    player.energy = 3
    play_from_empty_hand(ConjureBlade())
    generated, = player.card_manager.get_pile("draw_pile")
    assert isinstance(generated, Expunger)
    expunger = cast(Expunger, generated)
    assert (expunger.upgrade_level, expunger.damage, expunger.hits) == (
        int(upgraded), 15 if upgraded else 9, 3,
    )
    player.card_manager.get_pile("draw_pile").remove(expunger)
    if not upgraded:
        player.energy = 1
        play_from_empty_hand(reality)
        assert player.energy == 0
    player.energy = 1
    messages = observe_messages(monkeypatch)
    play_from_empty_hand(expunger)
    assert [m.hp_lost for m in messages if isinstance(m, DamageResolvedMessage) and m.card is expunger] == [
        15 if upgraded else 9
    ] * 3


@pytest.mark.parametrize("card_type", [InfiniteBlades, BattleHymn, Establishment])
@pytest.mark.parametrize("upgraded", [False, True])
def test_upgraded_innate_power_enters_actual_opening_hand(card_type, upgraded):
    card = card_type()
    if upgraded:
        assert card.upgrade()
    assert card.innate is upgraded
    assert card.cost == 1
    player, combat, observed = prepare_opening([card] + [Backstab() for _ in range(5)] + [Defend() for _ in range(8)])
    first_decision(combat)
    assert observed.draws == player.card_manager.get_pile("hand")
    assert any(getattr(c, "origin_card", None) is card for c in observed.draws) is upgraded


@pytest.mark.parametrize("card_type,generated_type", [(InfiniteBlades, Shiv), (BattleHymn, Smite)])
def test_upgraded_innate_power_still_generates_one_card_per_copy(card_type, generated_type):
    cards = [card_type(), card_type()]
    for card in cards:
        assert card.upgrade()
    player, combat, _ = prepare_opening(cards + [Defend() for _ in range(8)])
    game_state.combat = combat
    combat._init_combat()
    assert game_state.drive_actions() is None
    start_turn(combat)
    drawn = [card for card in player.card_manager.get_pile("hand") if isinstance(card, card_type)]
    assert len(drawn) == 2
    for card in drawn:
        play(card)
    assert player.energy == 1
    end_round(combat)
    start_turn(combat)
    assert sum(isinstance(card, generated_type) for card in player.card_manager.get_pile("hand")) == 2


@pytest.mark.parametrize("upgraded", [False, True])
def test_wave_of_the_hand_discards_and_still_weakens_both_enemies(upgraded):
    player, combat = prepare("watcher")
    combat.add_enemy(Cultist())
    card = WaveOfTheHand()
    if upgraded:
        assert card.upgrade()
    assert card.card_type is CardType.SKILL
    play_from_empty_hand(card)
    assert player.card_manager.get_card_location(card) == "discard_pile"
    play_from_empty_hand(Defend())
    assert [stacks(enemy, "Weak") for enemy in combat.enemies] == [1 + upgraded] * 2


@pytest.mark.parametrize("upgraded", [False, True])
def test_omega_power_leaves_play_without_exhausting(upgraded, monkeypatch):
    player, _ = prepare("watcher")
    card = Omega()
    if upgraded:
        assert card.upgrade()
    assert card.card_type is CardType.POWER
    assert not card.exhaust
    messages = observe_messages(monkeypatch)
    play_from_empty_hand(card)
    assert player.card_manager.get_card_location(card) is None
    assert not any(isinstance(m, CardExhaustedMessage) for m in messages)
    assert stacks(player, "Omega") == 50 + 10 * upgraded


@pytest.mark.parametrize("card_type,power", [(Blind, "Weak"), (Trip, "Vulnerable")])
@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("artifact", [False, True])
def test_target_upgrade_controls_selection_and_resolves_every_enemy(card_type, power, upgraded, artifact, monkeypatch):
    _, combat = prepare()
    first, second = combat.enemies[0], Cultist()
    combat.add_enemy(second)
    if artifact:
        first.add_power(ArtifactPower(amount=1))
    card = card_type()
    if upgraded:
        assert card.upgrade()
    assert card.target_type is (TargetType.ENEMY_ALL if upgraded else TargetType.ENEMY_SELECT)
    messages = observe_messages(monkeypatch)
    selections = []
    execute = InputRequestAction.execute

    def record_selection(action):
        selections.append(action.request)
        return execute(action)

    monkeypatch.setattr(InputRequestAction, "execute", record_selection)
    play_from_empty_hand(card)
    assert len(selections) == (0 if upgraded else 1)
    assert [m.targets for m in messages if isinstance(m, CardPlayedMessage) and m.card is card] == [
        [first, second] if upgraded else [first]
    ]
    assert (stacks(first, power), stacks(second, power)) == (0 if artifact else 2, 2 if upgraded else 0)
    assert stacks(first, "Artifact") == 0
