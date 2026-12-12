"""A10 regressions through real card plays, draws and card-queue cleanup."""

from typing import cast

import pytest

from actions.card import DrawCardsAction, MoveCardAction
from actions.watcher import ChangeStanceAction
from cards.colorless.dazed import Dazed
from cards.colorless.doubt import Doubt
from cards.colorless.miracle import Miracle
from cards.colorless.pain import Pain
from cards.colorless.shiv import Shiv
from cards.colorless.slimed import Slimed
from cards.colorless.through_violence import ThroughViolence
from cards.colorless.wound import Wound
from cards.defect.claw import Claw
from cards.defect.go_for_the_eyes import GoForTheEyes
from cards.defect.scrape import Scrape
from cards.ironclad.defend import Defend
from cards.ironclad.fire_breathing import FireBreathing
from cards.ironclad.hemokinesis import Hemokinesis
from cards.ironclad.inflame import Inflame
from cards.ironclad.offering import Offering
from cards.ironclad.perfected_strike import PerfectedStrike
from cards.ironclad.power_through import PowerThrough
from cards.ironclad.strike import Strike
from cards.ironclad.whirlwind import Whirlwind
from cards.silent.backflip import Backflip
from cards.silent.escape_plan import EscapePlan
from cards.watcher.crush_joints import CrushJoints
from cards.watcher.deus_ex_machina import DeusExMachina
from cards.watcher.empty_mind import EmptyMind
from cards.watcher.fear_no_evil import FearNoEvil
from cards.watcher.follow_up import FollowUp
from cards.watcher.sash_whip import SashWhip
from cards.watcher.tranquility import Tranquility
from enemies.act1.cultist import Cultist
from enemies.act1.louse_intentions import LouseBiteIntention
from enemies.act2.spheric_guardian_intentions import DebuffAttackIntention, HardenIntention
from engine.game_state import game_state
from engine.messages import (
    BlockGainedMessage, CardDiscardedMessage, CardDrawnMessage, CardExhaustedMessage,
    DamageResolvedMessage, ShuffleMessage,
)
from engine.random_streams import StreamRandom, get_rng
from potions.global_potions import GamblersBrew
from powers.definitions.hex import HexPower
from powers.definitions.no_draw import NoDrawPower
from relics.global_relics.rare import UnceasingTop
from tests.test_a04_power_lifecycle import end_round, run, stacks, start_turn, use
from tests.test_a05_block_and_cleanup import observe_messages, play_from_empty_hand
from tests.test_combat_choice_protocols import play, prepare
from utils.types import StatusType


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("available", ["skill", "attack", "empty", "no_draw"])
def test_escape_plan_only_uses_the_result_of_its_own_draw(upgraded, available):
    player, _ = prepare("silent")
    escape, backflip = EscapePlan(), Backflip()
    if upgraded:
        assert escape.upgrade()
    manager = player.card_manager
    manager.piles["hand"] = [escape, backflip]
    if available != "empty":
        manager.piles["draw_pile"] = [Strike() if available == "attack" else Defend()]
    if available == "no_draw":
        player.add_power(NoDrawPower(owner=player))
    play(escape)
    expected = (5 if upgraded else 3) if available == "skill" else 0
    assert player.block == expected
    assert player.get_power("Escape Plan Check") is None
    player.remove_power("No Draw")
    play(backflip)
    assert player.block == expected + 5


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("blocked", [False, True])
def test_scrape_follows_draw_limits_and_uses_exactly_its_own_draws(upgraded, blocked, monkeypatch):
    player, _ = prepare("defect")
    scrape = Scrape()
    if upgraded:
        assert scrape.upgrade()
    zero, normal, x_cost, unplayable = Claw(), Defend(), Whirlwind(), Wound()
    already_in_hand = Defend()
    manager = player.card_manager
    manager.piles["hand"] = [scrape, already_in_hand]
    cards = [zero, normal, x_cost, unplayable] + ([Defend()] if upgraded else [])
    manager.piles["draw_pile"] = list(reversed(cards))
    if blocked:
        player.add_power(NoDrawPower(owner=player))
    messages = observe_messages(monkeypatch)
    play(scrape)
    assert [m.card for m in messages if isinstance(m, CardDrawnMessage)] == ([] if blocked else cards)
    assert [m.card for m in messages if isinstance(m, CardDiscardedMessage)] == ([] if blocked else cards[1:])
    assert manager.get_pile("hand") == ([already_in_hand] if blocked else [already_in_hand, zero])


@pytest.mark.parametrize("location", ["hand", "draw_pile", "discard_pile", "exhaust_pile"])
def test_pain_triggers_only_while_it_is_in_hand(location):
    player, _ = prepare()
    pain, played = Pain(), Defend()
    manager = player.card_manager
    manager.piles["draw_pile"] = [pain]
    run(DrawCardsAction(1))
    if location != "hand":
        run(MoveCardAction(pain, src_pile="hand", dst_pile=location))
    manager.get_pile("hand").append(played)
    hp = player.hp
    play(played)
    assert player.hp == hp - int(location == "hand")


@pytest.mark.parametrize("count", [0, 1, 2])
@pytest.mark.parametrize("has_draw_pile", [False, True])
def test_gamblers_brew_discards_the_whole_selection_before_one_draw(count, has_draw_pile, monkeypatch):
    player, _ = prepare()
    manager = player.card_manager
    first, second = Strike(), Defend()
    chosen = [first, second][:count]
    manager.piles["hand"] = [first, second]
    if has_draw_pile:
        manager.piles["draw_pile"] = [Claw(), Defend()]
    events = []
    shuffled = []
    publish = game_state.publish_message

    def record(message, **kwargs):
        if isinstance(message, CardDiscardedMessage):
            events.append(("discard", message.card))
        if isinstance(message, ShuffleMessage):
            events.append(("shuffle", None))
            shuffled.append(manager.get_pile("draw_pile").copy())
        if isinstance(message, CardDrawnMessage):
            events.append(("draw", message.card))
        return publish(message, **kwargs)

    monkeypatch.setattr(game_state, "publish_message", record)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", lambda _: list(range(count)))
    use(GamblersBrew(), player)
    assert [event[0] for event in events] == (
        ["discard"] * count + (["shuffle"] if count and not has_draw_pile else []) + ["draw"] * count
    )
    assert events[:count] == [("discard", card) for card in chosen]
    if count and not has_draw_pile:
        assert len(shuffled) == 1
        assert set(shuffled[0]) == set(chosen)


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("drawn_type", [Wound, Doubt, Defend])
def test_fire_breathing_hits_both_enemies_only_for_status_or_curse(upgraded, drawn_type):
    player, combat = prepare()
    combat.add_enemy(Cultist())
    play_from_empty_hand(FireBreathing(), upgraded=upgraded)
    before = [enemy.hp for enemy in combat.enemies]
    player.card_manager.piles["draw_pile"] = [drawn_type()]
    run(DrawCardsAction(1))
    damage = (10 if upgraded else 6) if drawn_type is not Defend else 0
    assert [enemy.hp for enemy in combat.enemies] == [hp - damage for hp in before]


@pytest.mark.parametrize("amount", [1, 2])
@pytest.mark.parametrize("card_type", [Strike, Defend, Inflame, Slimed])
def test_hex_inserts_dazed_for_non_attacks_using_card_random(amount, card_type):
    player, _ = prepare()
    player.add_power(HexPower(amount=amount, owner=player))
    initial = [Claw(), Defend(), Strike()]
    player.card_manager.piles["draw_pile"] = initial.copy()
    rng = cast(StreamRandom, get_rng("card_random"))
    rng.seed(23)
    expected = StreamRandom(23)
    expected_draw = initial.copy()
    if card_type is not Strike:
        for _ in range(amount):
            expected_draw.insert(expected.randint(0, len(expected_draw) - 1), Dazed())
    play_from_empty_hand(card_type())
    draw = player.card_manager.get_pile("draw_pile")
    assert list(map(type, draw)) == list(map(type, expected_draw))
    assert [card for card in draw if card in initial] == initial
    assert not any(isinstance(card, Dazed) for card in player.card_manager.get_pile("discard_pile"))
    assert rng.export_state() == expected.export_state()


def test_unceasing_top_draws_again_after_the_second_real_empty_hand(monkeypatch):
    player, _ = prepare()
    player.relics.append(UnceasingTop())
    first, second, last = Shiv(), Shiv(), Defend()
    player.card_manager.piles["draw_pile"] = [last, second]
    messages = observe_messages(monkeypatch)
    play_from_empty_hand(first)
    assert player.card_manager.get_pile("hand") == [second]
    play(second)
    assert player.card_manager.get_pile("hand") == [last]
    assert [m.card for m in messages if isinstance(m, CardDrawnMessage)] == [second, last]


@pytest.mark.parametrize("boundary", ["double_empty", "no_draw", "player_ended"])
def test_unceasing_top_has_no_draw_when_it_cannot_trigger(boundary, monkeypatch):
    player, combat = prepare()
    player.relics.append(UnceasingTop())
    draw = [] if boundary == "double_empty" else [Defend()]
    player.card_manager.piles["draw_pile"] = draw.copy()
    if boundary == "no_draw":
        player.add_power(NoDrawPower(owner=player))
    if boundary == "player_ended":
        combat.player_turn_ended = True
    messages = observe_messages(monkeypatch)
    play_from_empty_hand(Shiv())
    assert player.card_manager.get_pile("draw_pile") == draw
    assert not any(isinstance(m, (CardDrawnMessage, ShuffleMessage)) for m in messages)
    assert game_state.action_queue.is_empty()


@pytest.mark.parametrize("card_type", [GoForTheEyes, FearNoEvil])
@pytest.mark.parametrize("move", ["ritual", "bite", "block_attack", "debuff_attack", "zero_attack"])
def test_cards_use_intent_attack_semantics_not_move_names(card_type, move):
    player, combat = prepare()
    enemy = combat.enemies[0]
    intent = {
        "ritual": enemy.intentions["ritual"],
        "bite": LouseBiteIntention(enemy, 5),
        "block_attack": HardenIntention(enemy, damage=9),
        "debuff_attack": DebuffAttackIntention(enemy, damage=7),
        "zero_attack": LouseBiteIntention(enemy, 0),
    }[move]
    enemy.current_intention = intent
    if move in ("ritual", "zero_attack"):
        assert intent.get_base_damage() == 0
    play_from_empty_hand(card_type())
    if card_type is GoForTheEyes:
        assert stacks(enemy, "Weak") == int(move != "ritual")
    else:
        assert player.status_manager.status == (StatusType.NEUTRAL if move == "ritual" else StatusType.CALM)


@pytest.mark.parametrize("upgraded,hand_count", [(False, 8), (False, 9), (True, 7), (True, 9)])
def test_deus_ex_machina_exhaust_frees_a_slot_before_miracle_generation(upgraded, hand_count, monkeypatch):
    player, _ = prepare("watcher")
    deus = DeusExMachina()
    if upgraded:
        assert deus.upgrade()
    manager = player.card_manager
    manager.piles["hand"] = [Defend() for _ in range(hand_count)]
    manager.piles["draw_pile"] = [deus]
    messages = observe_messages(monkeypatch)
    run(DrawCardsAction(1))
    assert manager.get_pile("exhaust_pile") == [deus]
    total = 3 if upgraded else 2
    in_hand = min(total, 10 - hand_count)
    assert sum(isinstance(card, Miracle) for card in manager.get_pile("hand")) == in_hand
    assert sum(isinstance(card, Miracle) for card in manager.get_pile("discard_pile")) == total - in_hand
    assert sum(isinstance(m, CardExhaustedMessage) and m.card is deus for m in messages) == 1


@pytest.mark.parametrize("upgraded", [False, True])
def test_perfected_strike_counts_self_before_and_during_the_hit(upgraded, monkeypatch):
    player, _ = prepare()
    card = PerfectedStrike()
    if upgraded:
        assert card.upgrade()
    player.card_manager.piles["hand"] = [card]
    player.card_manager.piles["draw_pile"] = [Strike() for _ in range(3)]
    player.card_manager.piles["discard_pile"] = [Strike()]
    player.card_manager.piles["exhaust_pile"] = [Strike()]
    expected = 21 if upgraded else 16
    assert card.damage == expected
    messages = observe_messages(monkeypatch)
    play(card)
    assert [m.hp_lost for m in messages if isinstance(m, DamageResolvedMessage) and m.card is card] == [expected]


@pytest.mark.parametrize("upgraded", [False, True])
def test_ironclad_multi_effect_cards_keep_their_own_action_order(upgraded, monkeypatch):
    player, _ = prepare()
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(6)]
    hemokinesis, offering, power_through = Hemokinesis(), Offering(), PowerThrough()
    snapshots = []
    publish = game_state.publish_message

    def record(message, **kwargs):
        if isinstance(message, DamageResolvedMessage) and message.card is hemokinesis:
            snapshots.append(("hit", player.hp))
        if isinstance(message, CardDrawnMessage):
            snapshots.append(("draw", player.hp, player.energy))
        if isinstance(message, BlockGainedMessage):
            snapshots.append(("block", sum(isinstance(c, Wound) for c in player.card_manager.get_pile("hand"))))
        return publish(message, **kwargs)

    monkeypatch.setattr(game_state, "publish_message", record)
    initial_hp = player.hp
    play_from_empty_hand(hemokinesis, upgraded=upgraded)
    play_from_empty_hand(offering, upgraded=upgraded)
    play_from_empty_hand(power_through, upgraded=upgraded)
    assert snapshots == (
        [("hit", initial_hp - 2)]
        + [("draw", initial_hp - 8, 11)] * (5 if upgraded else 3)
        + [("block", 2)]
    )


@pytest.mark.parametrize("card_type,prior_type", [
    (CrushJoints, Tranquility), (SashWhip, ThroughViolence), (FollowUp, ThroughViolence),
])
@pytest.mark.parametrize("across_rounds", [False, True])
@pytest.mark.parametrize("matching", [False, True])
def test_watcher_uses_combat_play_history_even_when_discard_disagrees(card_type, prior_type, across_rounds, matching):
    player, combat = prepare("watcher")
    if not matching:
        prior_type = ThroughViolence if prior_type is Tranquility else Tranquility
    prior = prior_type()
    play_from_empty_hand(prior)
    if across_rounds:
        end_round(combat)
        start_turn(combat)
    player.card_manager.piles["discard_pile"] = [Strike() if prior_type is Tranquility else Defend()]
    assert player.card_manager.get_pile("exhaust_pile") == [prior]
    energy = player.energy
    play_from_empty_hand(card_type())
    enemy = combat.enemies[0]
    if card_type is CrushJoints:
        assert stacks(enemy, "Vulnerable") == int(matching)
    elif card_type is SashWhip:
        assert stacks(enemy, "Weak") == int(matching)
    else:
        assert player.energy == energy - 1 + int(matching)


@pytest.mark.parametrize("upgraded", [False, True])
def test_empty_mind_draws_in_calm_then_leaves_and_grants_energy(upgraded, monkeypatch):
    player, _ = prepare("watcher")
    run(ChangeStanceAction(StatusType.CALM))
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(4)]
    observed = []
    publish = game_state.publish_message

    def record(message, **kwargs):
        if isinstance(message, CardDrawnMessage):
            observed.append((player.status_manager.status, player.energy))
        return publish(message, **kwargs)

    monkeypatch.setattr(game_state, "publish_message", record)
    play_from_empty_hand(EmptyMind(), upgraded=upgraded)
    assert observed == [(StatusType.CALM, 9)] * (3 if upgraded else 2)
    assert player.status_manager.status == StatusType.NEUTRAL and player.energy == 11
