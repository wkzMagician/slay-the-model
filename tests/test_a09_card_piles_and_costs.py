"""A09 regressions for pile ownership, prices and energy through real combat."""

from typing import cast

import pytest

from actions.card import DrawCardsAction, ExhaustCardAction, MoveCardAction
from actions.combat import GainEnergyAction
from cards.base import COST_UNPLAYABLE
from cards.colorless.doubt import Doubt
from cards.colorless.forethought import Forethought
from cards.colorless.secret_technique import SecretTechnique
from cards.colorless.secret_weapon import SecretWeapon
from cards.colorless.shiv import Shiv
from cards.colorless.slimed import Slimed
from cards.colorless.wound import Wound
from cards.defect.recycle import Recycle
from cards.ironclad.bash import Bash
from cards.ironclad.corruption import Corruption
from cards.ironclad.defend import Defend
from cards.ironclad.dual_wield import DualWield
from cards.ironclad.havoc import Havoc
from cards.ironclad.inflame import Inflame
from cards.ironclad.sentinel import Sentinel
from cards.ironclad.strike import Strike
from cards.ironclad.whirlwind import Whirlwind
from cards.silent.bullet_time import BulletTime
from cards.silent.malaise import Malaise
from cards.silent.setup import Setup
from cards.watcher.establishment import Establishment
from cards.watcher.fasting import Fasting
from cards.watcher.omniscience import Omniscience
from cards.watcher.protect import Protect
from cards.watcher.swivel import Swivel
from cards.watcher.tantrum import Tantrum
from engine.game_state import game_state
from engine.messages import CardDrawnMessage, CardExhaustedMessage, CardPlayedMessage
from engine.random_streams import StreamRandom, get_rng
from potions.global_potions import LiquidMemories, SneckoOil
from powers.definitions.artifact import ArtifactPower
from relics.global_relics.boss import RunicPyramid, SacredBark
from tests.test_a04_power_lifecycle import end_round, run, stacks, start_turn, use
from tests.test_a05_block_and_cleanup import observe_messages, play_from_empty_hand
from tests.test_combat_choice_protocols import play, prepare
from utils.types import StatusType


@pytest.mark.parametrize("failure", ["wrong_source", "invalid_source", "invalid_destination", "full_hand"])
def test_failed_transfer_keeps_card_and_cost_in_original_pile(failure):
    player, _ = prepare()
    manager = player.card_manager
    card = Bash()
    manager.piles["discard_pile"] = [card]
    source, destination = "discard_pile", "hand"
    if failure == "wrong_source":
        source = "draw_pile"
    elif failure == "invalid_source":
        source = "unused"
    elif failure == "invalid_destination":
        destination = "unused"
    else:
        manager.piles["hand"] = [Defend() for _ in range(manager.HAND_LIMIT)]
    snapshot = {name: cards.copy() for name, cards in manager.piles.items()}
    run(MoveCardAction(card, source, destination, cost_for_turn=0))
    assert manager.piles == snapshot
    assert card.cost == 2 and card.cost_until_end_of_turn is None


def test_failed_or_repeated_exhaust_does_not_announce_or_trigger(monkeypatch):
    player, _ = prepare()
    card = Sentinel()
    player.card_manager.piles["hand"] = [card]
    messages = observe_messages(monkeypatch)
    run(ExhaustCardAction(card, source_pile="draw_pile"))
    assert player.energy == 10
    run(ExhaustCardAction(card, source_pile="hand"))
    assert player.energy == 12
    run(ExhaustCardAction(card))
    assert player.energy == 12
    assert player.card_manager.get_pile("exhaust_pile") == [card]
    assert [m.card for m in messages if isinstance(m, CardExhaustedMessage)] == [card]


@pytest.mark.parametrize("target_type", [Defend, Strike, Shiv, Doubt])
def test_omniscience_plays_draw_pile_original_and_disposable_copy_once_each(target_type, monkeypatch):
    player, _ = prepare("watcher")
    card, target, hand_card = Omniscience(), target_type(), Bash()
    player.card_manager.piles["hand"] = [card, hand_card]
    player.card_manager.piles["draw_pile"] = [target]
    messages = observe_messages(monkeypatch)
    play(card)
    used = [m.card for m in messages if isinstance(m, CardPlayedMessage)]
    assert used[0] is card
    if target_type is Doubt:
        assert used == [card]
    else:
        original, copy = used[1:]
        assert original is target
        assert copy is not target and type(copy) is target_type
        assert player.card_manager.get_card_location(copy) is None
    assert player.card_manager.get_pile("hand") == [hand_card]
    assert set(player.card_manager.get_pile("exhaust_pile")) == {card, target}
    assert not any(player.card_manager.get_pile(pile) for pile in ("draw_pile", "discard_pile", "limbo"))


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("target_type", [Strike, Inflame])
def test_dual_wield_pays_one_and_copies_one_chosen_card_independently(upgraded, target_type):
    player, _ = prepare()
    card, target, second_candidate = DualWield(), target_type(), Bash()
    if upgraded:
        assert card.upgrade()
    target.upgrade()
    player.card_manager.piles["hand"] = [card, target, second_candidate]
    play(card)
    copies = [c for c in player.card_manager.get_pile("hand") if isinstance(c, target_type) and c is not target]
    assert len(copies) == len(set(copies)) == (2 if upgraded else 1)
    assert all(c.upgrade_level == target.upgrade_level for c in copies)
    assert player.energy == 9
    used = copies[0]
    play(used)
    assert player.card_manager.get_card_location(target) == "hand"
    assert player.card_manager.get_card_location(used) == ("discard_pile" if target_type is Strike else None)


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("forced_exhaust", [False, True])
def test_tantrum_has_one_final_destination(upgraded, forced_exhaust):
    player, _ = prepare("watcher")
    card = Tantrum()
    if upgraded:
        assert card.upgrade()
    if forced_exhaust:
        player.card_manager.piles["draw_pile"] = [card]
        play_from_empty_hand(Havoc())
    else:
        player.card_manager.piles["draw_pile"] = [Defend(), Strike()]
        play_from_empty_hand(card)
    assert player.status_manager.status == StatusType.WRATH
    assert [name for name, pile in player.card_manager.piles.items() if card in pile] == [
        "exhaust_pile" if forced_exhaust else "draw_pile"
    ]
    assert not game_state.pending_card_plays and not game_state.active_card_plays


@pytest.mark.parametrize("has_discard", [False, True])
@pytest.mark.parametrize("upgraded", [False, True])
def test_havoc_reuses_shuffle_top_play_with_empty_draw_pile(has_discard, upgraded):
    player, _ = prepare()
    top = Defend()
    if has_discard:
        player.card_manager.piles["discard_pile"] = [top]
    shuffle = cast(StreamRandom, get_rng("shuffle"))
    shuffle.seed(1)
    expected = StreamRandom(1)
    if has_discard:
        expected.random_long()
    play_from_empty_hand(Havoc(), upgraded=upgraded)
    assert shuffle.export_state() == expected.export_state()
    assert player.card_manager.get_pile("exhaust_pile") == ([top] if has_discard else [])
    assert player.block == (5 if has_discard else 0)
    assert player.energy == (10 if upgraded else 9)


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("chosen_type", [Strike, Wound])
def test_setup_puts_the_chosen_card_on_top_for_real_draw(upgraded, chosen_type):
    player, _ = prepare("silent")
    card, chosen, existing = Setup(), chosen_type(), Defend()
    if upgraded:
        assert card.upgrade()
    player.card_manager.piles["hand"] = [card, chosen]
    player.card_manager.piles["draw_pile"] = [existing]
    play(card)
    assert player.card_manager.get_pile("draw_pile") == [existing, chosen]
    run(DrawCardsAction(1))
    assert player.card_manager.get_pile("hand") == [chosen]
    assert chosen.cost == (COST_UNPLAYABLE if chosen_type is Wound else 0)
    assert chosen.can_play()[0] is (chosen_type is Strike)


@pytest.mark.parametrize("card_type,candidate_type,other_type", [
    (SecretTechnique, Defend, Strike), (SecretWeapon, Strike, Defend),
])
@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("has_candidate", [False, True])
def test_secret_cards_can_play_with_or_without_matching_draw_pile_cards(
    card_type, candidate_type, other_type, upgraded, has_candidate, monkeypatch,
):
    player, _ = prepare()
    card = card_type()
    if upgraded:
        assert card.upgrade()
    other, candidate = other_type(), candidate_type()
    player.card_manager.piles["draw_pile"] = [other, candidate] if has_candidate else [other]
    messages = observe_messages(monkeypatch)
    assert card.can_play()[0]
    play_from_empty_hand(card)
    assert player.card_manager.get_pile("draw_pile") == [other]
    assert player.card_manager.get_pile("hand") == ([candidate] if has_candidate else [])
    assert player.card_manager.get_card_location(card) == ("discard_pile" if upgraded else "exhaust_pile")
    assert not any(isinstance(m, CardDrawnMessage) for m in messages)


def test_slimed_exhausts_through_play_cleanup_and_releases_limbo(monkeypatch):
    player, _ = prepare()
    card = Slimed()
    messages = observe_messages(monkeypatch)
    assert card.exhaust
    play_from_empty_hand(card)
    assert player.energy == 9
    assert player.card_manager.get_pile("exhaust_pile") == [card]
    assert not player.card_manager.get_pile("limbo") and not player.card_manager.get_pile("discard_pile")
    assert [m.card for m in messages if isinstance(m, CardExhaustedMessage)] == [card]


@pytest.mark.parametrize("bark", [False, True])
@pytest.mark.parametrize("hand_count", [0, 9, 10])
def test_liquid_memories_retries_empty_selection_and_discounts_only_returned_cards(bark, hand_count, monkeypatch):
    player, _ = prepare()
    if bark:
        player.relics.append(SacredBark())
    cards = [Bash(), Strike(), Defend()]
    player.card_manager.piles["discard_pile"] = cards.copy()
    player.card_manager.piles["hand"] = [Defend() for _ in range(hand_count)]
    amount = 2 if bark else 1
    answers = iter([[], list(range(amount))])
    requests = []

    def select(request):
        requests.append(request)
        assert request.must_select and request.max_select == amount
        assert len(request.options) == 3
        return next(answers)

    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    use(LiquidMemories(), player)
    assert len(requests) == 2
    returned = min(amount, 10 - hand_count)
    assert player.card_manager.get_pile("hand")[hand_count:] == cards[:returned]
    assert player.card_manager.get_pile("discard_pile") == cards[returned:]
    assert [card.cost_until_end_of_turn for card in cards] == [0] * returned + [None] * (3 - returned)


@pytest.mark.parametrize("source_type", [BulletTime, Forethought, Setup])
def test_temp_costs_cannot_make_wound_playable(source_type):
    player, _ = prepare("silent")
    source, wound = source_type(), Wound()
    player.card_manager.piles["hand"] = [source, wound]
    play(source)
    if source_type is not BulletTime:
        run(DrawCardsAction(1))
    assert wound.cost == COST_UNPLAYABLE
    assert not wound.can_play()[0]
    play(wound)
    assert player.card_manager.get_card_location(wound) == "hand"


@pytest.mark.parametrize("preexisting", [False, True])
def test_corruption_makes_skills_free_before_and_after_the_draw(preexisting):
    player, _ = prepare()
    card, defend = Corruption(), Defend()
    player.card_manager.piles["hand"] = [card, defend] if preexisting else [card]
    if not preexisting:
        player.card_manager.piles["draw_pile"] = [defend]
    play(card)
    if not preexisting:
        run(DrawCardsAction(1))
    assert defend.cost == 0
    energy = player.energy
    play(defend)
    assert player.energy == energy
    assert player.card_manager.get_pile("exhaust_pile") == [defend]
    assert player.block == 5
    game_state.combat = None
    assert defend.cost == 1


def test_corruption_still_spends_x_for_malaise():
    player, combat = prepare()
    play_from_empty_hand(Corruption())
    player.energy = 3
    card = Malaise()
    play_from_empty_hand(card)
    assert player.energy == 0
    assert stacks(combat.enemies[0], "Weak") == 3


@pytest.mark.parametrize("copies", [1, 2])
@pytest.mark.parametrize("cross_turn", [False, True])
def test_swivel_charges_apply_to_later_draws_and_survive_round_end(copies, cross_turn):
    player, combat = prepare("watcher")
    player.relics.append(RunicPyramid())
    for _ in range(copies):
        play_from_empty_hand(Swivel())
    if cross_turn:
        end_round(combat)
        start_turn(combat)
    assert stacks(player, "Swivel") == copies
    cards = [Strike() for _ in range(copies + 1)]
    player.card_manager.piles["draw_pile"] = list(reversed(cards))
    run(DrawCardsAction(len(cards)))
    energy = player.energy
    for card in cards[:copies]:
        assert card.cost == 0
        play(card)
        assert player.energy == energy
    play(cards[-1])
    assert player.energy == energy - 1
    assert not player.has_power("Swivel")


def test_swivel_free_x_attack_still_uses_current_energy_for_x():
    player, combat = prepare("watcher")
    play_from_empty_hand(Swivel())
    player.energy = 3
    hp = combat.enemies[0].hp
    play_from_empty_hand(Whirlwind())
    assert player.energy == 3 and combat.enemies[0].hp == hp - 15
    assert not player.has_power("Swivel")


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("target_type", [Bash, Whirlwind])
def test_recycle_exhaust_message_precedes_energy_refund(upgraded, target_type, monkeypatch):
    player, _ = prepare("defect")
    card, target = Recycle(), target_type()
    if upgraded:
        assert card.upgrade()
    player.card_manager.piles["hand"] = [card, target]
    at_exhaust = []
    publish = game_state.publish_message

    def record(message, **kwargs):
        if isinstance(message, CardExhaustedMessage):
            at_exhaust.append((message.card, player.energy, player.card_manager.get_card_location(message.card)))
        return publish(message, **kwargs)

    monkeypatch.setattr(game_state, "publish_message", record)
    play(card)
    paid = 10 if upgraded else 9
    assert at_exhaust == [(target, paid, "exhaust_pile")]
    assert player.energy == paid + (paid if target_type is Whirlwind else 2)


def test_oil_written_cost_survives_recharge_and_redraw_until_combat_reset(monkeypatch):
    player, combat = prepare()
    original, sentinel = Bash(), Wound()
    player.deck = [original]
    player.card_manager.reset_for_combat()
    card = player.card_manager.get_pile("draw_pile")[0]
    player.card_manager.piles["hand"] = [sentinel]
    monkeypatch.setattr(get_rng("card_random"), "randint", lambda _low, _high: 0)
    use(SneckoOil(), player)
    assert card._cost == card.cost_until_end_of_turn == 0
    assert sentinel.cost == COST_UNPLAYABLE and sentinel.cost_until_end_of_turn is None
    end_round(combat)
    start_turn(combat)
    run(DrawCardsAction(2))
    assert card in player.card_manager.get_pile("hand")
    assert card.cost == 0 and card.cost_until_end_of_turn is None
    player.card_manager.reset_for_combat()
    assert player.deck[0].cost == player.card_manager.get_pile("draw_pile")[0].cost == 2


def test_oil_unchanged_roll_preserves_existing_turn_cost(monkeypatch):
    player, _ = prepare()
    card = Bash()
    card.cost_until_end_of_turn = 1
    player.card_manager.piles["hand"] = [card]
    monkeypatch.setattr(get_rng("card_random"), "randint", lambda _low, _high: 2)
    use(SneckoOil(), player)
    assert card._cost == 2 and card.cost == 1


@pytest.mark.parametrize("starting,gain,result", [(3, 2, 5), (998, 5, 999), (999, 1, 999)])
def test_energy_gain_caps_at_999(starting, gain, result):
    player, _ = prepare()
    player.energy = starting
    run(GainEnergyAction(gain))
    assert player.energy == result


@pytest.mark.parametrize("copies", [1, 2])
def test_establishment_counts_all_stacks_on_actual_retained_cards(copies):
    player, combat = prepare("watcher")
    for _ in range(copies):
        play_from_empty_hand(Establishment(), upgraded=True)
    retained, discarded = Protect(), Defend()
    player.card_manager.piles["hand"] = [retained, discarded]
    end_round(combat)
    start_turn(combat)
    assert player.card_manager.get_pile("hand") == [retained]
    assert retained.cost == 2 - copies and discarded.cost == 1


@pytest.mark.parametrize("artifact", [0, 1])
def test_fasting_penalty_stacks_only_for_successful_applications(artifact):
    player, combat = prepare("watcher")
    start_turn(combat)
    player.energy = 10
    if artifact:
        player.add_power(ArtifactPower(amount=artifact))
    for _ in range(2):
        play_from_empty_hand(Fasting())
    assert stacks(player, "Strength") == stacks(player, "Dexterity") == 6
    assert stacks(player, "Fasting") == 2 - artifact
    end_round(combat)
    start_turn(combat)
    assert player.energy == player.max_energy - (2 - artifact)
