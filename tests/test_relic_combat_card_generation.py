"""Exercise the generation boundaries of Dead Branch, Enchiridion and Toolbox."""
from typing import cast

import pytest

from actions.base import LambdaAction
from actions.card import AddCardAction, ExhaustCardAction
from cards.ironclad.defend import Defend
from cards.ironclad.strike import Strike
from engine.card_pools import current_pools, definitions, original_id
from engine.game_state import game_state
from engine.random_streams import StreamRandom, get_rng
from relics.global_relics.event import Enchiridion
from relics.global_relics.rare import DeadBranch
from relics.global_relics.shop import Toolbox
from tests.test_deferred_damage_protocols import prepare as prepare_combat
from tests.test_opening_draw_protocol import first_decision, prepare as prepare_opening
from utils.types import CardType


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("full_hand", [False, True])
def test_dead_branch_selects_at_exhaust_before_resolving_the_queue(seed, full_hand):
    player, _, _ = prepare_combat()
    player.relics.append(DeadBranch())
    hand = player.card_manager.get_pile("hand")
    target = Strike()
    player.card_manager.get_pile("discard_pile").append(target)
    if full_hand:
        hand.extend(Defend() for _ in range(10))
    rng = cast(StreamRandom, get_rng("card_random"))
    rng.seed(seed)
    reference = StreamRandom(seed)
    candidates = current_pools().candidates(["ironclad"], pool_kind="combat")
    expected = candidates[reference.random_int(len(candidates) - 1)]
    later = []
    game_state.add_action(LambdaAction(lambda: later.append(rng.random_int(99))))

    ExhaustCardAction(target, source_pile="discard_pile").execute()
    assert rng.export_state() == reference.export_state()
    assert target in player.card_manager.get_pile("exhaust_pile")
    assert len(hand) == (10 if full_hand else 0)
    generated = cast(AddCardAction, game_state.action_queue.queue[-1]).card
    assert original_id(generated) == expected

    game_state.drive_actions()
    assert later == [reference.random_int(99)]
    assert rng.export_state() == reference.export_state()
    assert generated in player.card_manager.get_pile("discard_pile" if full_hand else "hand")


@pytest.mark.parametrize("seed", range(8))
def test_enchiridion_selects_before_opening_draw_and_is_free_through_first_turn(seed):
    player, combat, observed = prepare_opening([Defend() for _ in range(8)], [Enchiridion()])
    rng = cast(StreamRandom, get_rng("card_random"))
    rng.seed(seed)
    ref = StreamRandom(seed)
    candidates = current_pools().candidates([player.namespace], card_types=[CardType.POWER], pool_kind="combat")
    expected = candidates[ref.random_int(len(candidates) - 1)]

    combat._init_combat()
    assert rng.export_state() == ref.export_state()
    assert not observed.draws
    game_state.drive_actions()
    hand = player.card_manager.get_pile("hand")
    generated = hand[0]
    assert original_id(generated) == expected
    assert generated.card_type == CardType.POWER
    assert len(observed.draws) == 5 and generated not in observed.draws
    assert generated.cost == 0

    assert combat._execute_player_start_phase() is None
    assert generated.cost == 0 and generated.cost_until_end_of_turn == 0
    assert combat._execute_player_end_phase() is None
    assert generated.cost_until_end_of_turn is None and generated.cost == generated._cost
    assert generated in player.card_manager.get_pile("discard_pile")
    assert rng.export_state() == ref.export_state()


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("reverse_inventory", [False, True])
def test_toolbox_offers_distinct_cards_before_opening_draw(seed, reverse_inventory, monkeypatch):
    relics = [Enchiridion(), Toolbox()]
    if reverse_inventory:
        relics.reverse()
    player, combat, observed = prepare_opening([Defend() for _ in range(8)], relics)
    rng = cast(StreamRandom, get_rng("card_random"))
    rng.seed(seed)
    ref = StreamRandom(seed)
    powers = current_pools().candidates([player.namespace], card_types=[CardType.POWER], pool_kind="combat")
    power = powers[ref.random_int(len(powers) - 1)]
    colorless = current_pools().candidates(["colorless"], pool_kind="combat")
    expected = []
    while len(expected) < 3:
        card_id = colorless[ref.random_int(len(colorless) - 1)]
        if card_id not in expected:
            expected.append(card_id)
    selected = []

    def choose(request):
        assert request.must_select and request.max_select == 1
        assert not observed.draws
        assert [original_id(card) for card in player.card_manager.get_pile("hand")] == [power]
        cards = [option.actions[0].card for option in request.options]
        assert [original_id(card) for card in cards] == expected
        assert rng.export_state() == ref.export_state()
        selected.append(cards[1])
        return [1]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    first_decision(combat)

    assert len(selected) == 1
    hand = player.card_manager.get_pile("hand")
    chosen = selected[0]
    assert hand[1] is chosen and chosen.cost_until_end_of_turn is None
    assert chosen._cost == definitions()[expected[1]].make_card()._cost
    assert len(observed.draws) == 5 and chosen not in observed.draws
    assert rng.export_state() == ref.export_state()


def test_toolbox_full_hand_uses_existing_discard_path(monkeypatch):
    player, combat, observed = prepare_opening([Defend() for _ in range(8)], [Toolbox()])
    hand = player.card_manager.get_pile
    selected = []
    combat._init_combat()
    hand("hand").extend(Strike() for _ in range(10))

    def choose(request):
        assert not observed.draws
        selected.append(request.options[0].actions[0].card)
        return [0]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    game_state.drive_actions()
    assert len(hand("hand")) == 10
    assert hand("discard_pile") == selected
    assert len(selected) == 1 and selected[0].cost_until_end_of_turn is None
