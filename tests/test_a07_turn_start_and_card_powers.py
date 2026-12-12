"""A07 regressions through real card play and combat phases."""

import pytest

from cards.colorless.insight import Insight
from cards.colorless.miracle import Miracle
from cards.colorless.mayhem import Mayhem
from cards.colorless.shiv import Shiv
from cards.colorless.smite import Smite
from cards.colorless.the_bomb import TheBomb
from cards.defect.charge_battery import ChargeBattery
from cards.defect.claw import Claw
from cards.defect.creative_ai import CreativeAI
from cards.ironclad.brutality import Brutality
from cards.ironclad.combust import Combust
from cards.ironclad.dark_embrace import DarkEmbrace
from cards.ironclad.defend import Defend
from cards.ironclad.flame_barrier import FlameBarrier
from cards.ironclad.havoc import Havoc
from cards.ironclad.strike import Strike
from cards.silent.dodge_and_roll import DodgeAndRoll
from cards.silent.doppelganger import Doppelganger
from cards.silent.flying_knee import FlyingKnee
from cards.silent.infinite_blades import InfiniteBlades
from cards.silent.outmaneuver import Outmaneuver
from cards.silent.predator import Predator
from cards.watcher.battle_hymn import BattleHymn
from cards.watcher.collect import Collect
from cards.watcher.deva_form import DevaForm
from cards.watcher.pray import Pray
from cards.watcher.study import Study
from engine.game_state import game_state
from engine.messages import AnyHpLostMessage, CardDrawnMessage, CardPlayedMessage
from tests.test_a04_power_lifecycle import end_round, stacks, start_turn
from tests.test_a05_block_and_cleanup import observe_messages, play_from_empty_hand
from tests.test_combat_choice_protocols import play, prepare
from utils.types import CardType


@pytest.mark.parametrize("card_type,bonus,draw,block", [
    (Outmaneuver, 2, 0, 0), (FlyingKnee, 1, 0, 0), (ChargeBattery, 1, 0, 0),
    (Doppelganger, 3, 3, 0), (Predator, 0, 2, 0), (DodgeAndRoll, 0, 0, 4),
])
def test_delayed_card_rewards_wait_until_next_turn_and_fire_once(card_type, bonus, draw, block):
    player, combat = prepare()
    start_turn(combat)
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(6)]
    player.energy = 3
    play_from_empty_hand(card_type())
    end_round(combat)
    start_turn(combat)
    assert (player.energy, len(player.card_manager.piles["hand"]), player.block) == (3 + bonus, draw, block)
    end_round(combat)
    start_turn(combat)
    assert (player.energy, len(player.card_manager.piles["hand"]), player.block) == (3, 0, 0)


@pytest.mark.parametrize("copies", [1, 2])
def test_deva_persists_and_grows_one_per_stack_per_recharge(copies):
    player, combat = prepare("watcher")
    start_turn(combat)
    for _ in range(copies):
        play_from_empty_hand(DevaForm())
    for turn in (1, 2, 3):
        end_round(combat)
        start_turn(combat)
        assert player.energy == 3 + copies * turn


@pytest.mark.parametrize("copies", [1, 2])
def test_brutality_draws_before_one_combined_hp_loss(copies, monkeypatch):
    player, combat = prepare()
    start_turn(combat)
    for _ in range(copies):
        play_from_empty_hand(Brutality())
    end_round(combat)
    player.base_draw_count = 5
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(9)]
    messages = observe_messages(monkeypatch)
    before = player.hp
    start_turn(combat)
    events = [m for m in messages if isinstance(m, (CardDrawnMessage, AnyHpLostMessage))]
    assert [type(m) for m in events] == [CardDrawnMessage] * (5 + copies) + [AnyHpLostMessage]
    assert player.hp == before - copies


@pytest.mark.parametrize("copies", [0, 1, 2, 3])
def test_mayhem_extracts_each_top_card_after_normal_draw(copies, monkeypatch):
    player, combat = prepare()
    start_turn(combat)
    for _ in range(copies):
        play_from_empty_hand(Mayhem())
    end_round(combat)
    player.base_draw_count = 5
    auto = [Defend() for _ in range(4)]
    normal = [Strike() for _ in range(5)]
    player.card_manager.piles["draw_pile"] = auto + normal
    messages = observe_messages(monkeypatch)
    start_turn(combat)
    assert player.card_manager.piles["hand"] == list(reversed(normal))
    assert [m.card for m in messages if isinstance(m, CardPlayedMessage)] == list(reversed(auto))[:copies]
    assert player.card_manager.piles["draw_pile"] == auto[:4-copies]
    assert player.energy == 3 and not game_state.pending_card_plays


def test_mayhem_waits_for_brutality_bonus_draw(monkeypatch):
    player, combat = prepare()
    start_turn(combat)
    play_from_empty_hand(Mayhem())
    play_from_empty_hand(Brutality())
    end_round(combat)
    player.base_draw_count = 5
    autoplay, bonus = Defend(), Defend()
    normal = [Strike() for _ in range(5)]
    player.card_manager.piles["draw_pile"] = [autoplay, bonus, *normal]
    messages = observe_messages(monkeypatch)
    start_turn(combat)
    assert player.card_manager.piles["hand"] == [*reversed(normal), bonus]
    assert [m.card for m in messages if isinstance(m, CardPlayedMessage)] == [autoplay]


@pytest.mark.parametrize("card_type,generated_type", [
    (CreativeAI, CardType.POWER), (InfiniteBlades, CardType.ATTACK), (BattleHymn, CardType.ATTACK),
])
@pytest.mark.parametrize("copies", [1, 2])
def test_real_card_stack_generates_one_card_per_copy(card_type, generated_type, copies):
    player, combat = prepare("defect")
    start_turn(combat)
    for _ in range(copies):
        play_from_empty_hand(card_type())
    end_round(combat)
    start_turn(combat)
    hand = player.card_manager.piles["hand"]
    assert len(hand) == copies and all(card.card_type == generated_type for card in hand)
    if card_type is InfiniteBlades:
        assert all(isinstance(card, Shiv) for card in hand)
    if card_type is BattleHymn:
        assert all(isinstance(card, Smite) for card in hand)


@pytest.mark.parametrize("upgraded", [False, True])
def test_claw_grows_itself_and_normal_piles_by_two_after_damage(upgraded):
    player, combat = prepare("defect")
    enemy = combat.enemies[0]
    claw = Claw()
    if upgraded:
        claw.upgrade()
    other, draw, discard, exhausted = (Claw() for _ in range(4))
    player.card_manager.piles.update(hand=[claw, other], draw_pile=[draw], discard_pile=[discard], exhaust_pile=[exhausted])
    before = enemy.hp
    play(claw)
    base = 5 if upgraded else 3
    assert before - enemy.hp == base and claw.damage == base + 2
    assert [other.damage, draw.damage, discard.damage, exhausted.damage] == [5, 5, 5, 3]


@pytest.mark.parametrize("copies", [1, 2])
def test_combust_stacks_hp_loss_separately_from_damage(copies):
    player, combat = prepare()
    enemy = combat.enemies[0]
    for idx in range(copies):
        play_from_empty_hand(Combust(), upgraded=bool(idx))
    before = player.hp, enemy.hp
    assert combat._end_player_phase() is None
    assert (before[0] - player.hp, before[1] - enemy.hp) == (copies, 5 if copies == 1 else 12)


@pytest.mark.parametrize("gap", [0, 1])
def test_bombs_keep_separate_damage_and_timers(gap):
    _, combat = prepare()
    enemy = combat.enemies[0]
    enemy.max_hp = enemy.hp = 200
    play_from_empty_hand(TheBomb())
    for _ in range(gap):
        end_round(combat)
        start_turn(combat)
    play_from_empty_hand(TheBomb(), upgraded=True)
    for turn in range(1 + gap, 5):
        end_round(combat)
        assert enemy.hp == 200 - 40 * (turn >= 3) - 50 * (turn >= 3 + gap)
        start_turn(combat)


@pytest.mark.parametrize("upgraded", [False, True])
def test_pray_and_study_generate_expected_insights(upgraded):
    player, combat = prepare("watcher")
    play_from_empty_hand(Pray(), upgraded=upgraded)
    assert player.block == 0
    assert stacks(player, "Mantra") == (4 if upgraded else 3)
    assert len(player.card_manager.piles["draw_pile"]) == 1
    assert isinstance(player.card_manager.piles["draw_pile"][0], Insight)
    before = player.energy
    for _ in range(2):
        play_from_empty_hand(Study(), upgraded=upgraded)
    assert before - player.energy == 2 * (1 if upgraded else 2)
    for count in (3, 5):
        end_round(combat)
        assert len(player.card_manager.piles["draw_pile"]) == count
        start_turn(combat)


@pytest.mark.parametrize("energy,upgraded", [(0, False), (0, True), (3, False), (3, True)])
def test_collect_grants_one_upgraded_miracle_per_recharge(energy, upgraded):
    player, combat = prepare("watcher")
    player.energy = energy
    play_from_empty_hand(Collect(), upgraded=upgraded)
    duration = energy + upgraded
    for turn in range(duration + 1):
        end_round(combat)
        start_turn(combat)
        hand = player.card_manager.piles["hand"]
        assert len(hand) == min(turn + 1, duration)
        assert all(isinstance(card, Miracle) and card.upgrade_level == 1 for card in hand)
    assert not player.has_power("Collect")


@pytest.mark.parametrize("last_enemy", [False, True])
def test_real_dark_embrace_draws_for_exhaust_only_when_combat_continues(last_enemy):
    player, combat = prepare()
    enemy = combat.enemies[0]
    enemy.hp = 6 if last_enemy else 20
    play_from_empty_hand(DarkEmbrace())
    exhaust_card, draw_card = Strike(), Defend()
    player.card_manager.piles["draw_pile"] = [draw_card, exhaust_card]
    play_from_empty_hand(Havoc())
    assert exhaust_card in player.card_manager.piles["exhaust_pile"]
    assert enemy.is_dead() == last_enemy
    assert (draw_card in player.card_manager.piles["hand"]) is not last_enemy


@pytest.mark.parametrize("upgraded", [False, True])
def test_flame_barrier_discards_as_a_skill_and_reflects_before_expiring(upgraded):
    player, combat = prepare()
    start_turn(combat)
    card = FlameBarrier()
    play_from_empty_hand(card, upgraded=upgraded)
    assert card.card_type is CardType.SKILL
    assert player.card_manager.get_card_location(card) == "discard_pile"
    enemy = combat.enemies[0]
    before = enemy.hp
    enemy.current_intention = enemy.intentions["attack"]
    end_round(combat, idle=False)
    assert before - enemy.hp == (6 if upgraded else 4)
    start_turn(combat)
    assert not player.has_power("Flame Barrier")
