"""Regression coverage for the timing and RNG sequence of combat card generation."""
from typing import cast

import pytest

from actions.base import LambdaAction
from actions.combat_cards import PlayCardAction
from cards.colorless.chrysalis import Chrysalis
from cards.colorless.metamorphosis import Metamorphosis
from cards.colorless.transmutation import Transmutation
from cards.ironclad.defend import Defend
from cards.ironclad.strike import Strike
from engine.card_pools import current_pools, definitions, original_id
from engine.game_state import game_state
from engine.random_streams import StreamRandom, get_rng
from relics.global_relics.shop import ChemicalX
from tests.test_deferred_damage_protocols import prepare
from utils.types import CardType


@pytest.mark.parametrize(("card_class", "kind"), [(Chrysalis, CardType.SKILL), (Metamorphosis, CardType.ATTACK)])
@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("size", [0, 1, 3])
@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4, 5, 6, 7])
def test_draw_pile_generators_choose_before_inserting(card_class, kind, upgraded, size, seed):
    player, enemies, _ = prepare()
    pile = player.card_manager.piles["draw_pile"]
    pile.extend([Strike(), Defend(), Strike()][:size])
    expected = [original_id(card) for card in pile]
    source = cast(StreamRandom, get_rng("card_random"))
    source.seed(seed)
    before_shuffle = cast(StreamRandom, get_rng("shuffle")).export_state()
    reference = StreamRandom(seed)
    card = card_class()
    if upgraded:
        card.upgrade()
    count = 5 if upgraded else 3
    candidates = current_pools().candidates(["ironclad"], card_types=[kind], pool_kind="combat")
    chosen = [candidates[reference.random_int(len(candidates) - 1)] for _ in range(count)]

    card.on_play(enemies)

    assert source.export_state() == reference.export_state()
    assert [original_id(card) for card in pile] == expected
    originals = list(pile)
    for card_id in chosen:
        index = reference.random_int(len(expected) - 1) if expected else 0
        expected.insert(index, card_id)
        game_state.action_queue.execute_next()
        assert source.export_state() == reference.export_state()
        assert [original_id(card) for card in pile] == expected
        generated = pile[index]
        printed = definitions()[card_id].make_card()._cost
        assert generated._cost == min(printed, 0)
    if originals:
        assert pile[-1] is originals[-1]
    assert len({id(card) for card in pile}) == len(pile)
    assert cast(StreamRandom, get_rng("shuffle")).export_state() == before_shuffle


@pytest.mark.parametrize("energy", [0, 3])
@pytest.mark.parametrize("chemical_x", [False, True])
@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("hand_size", [0, 9, 10])
def test_transmutation_selects_full_batch_at_queued_resolution(energy, chemical_x, upgraded, hand_size):
    player, enemies, _ = prepare()
    hand = player.card_manager.piles["hand"]
    hand.extend(Strike() for _ in range(hand_size))
    discard = player.card_manager.piles["discard_pile"]
    if chemical_x:
        player.relics.append(ChemicalX())
    card = Transmutation()
    if upgraded:
        card.upgrade()
    setattr(card, "_x_cost_energy", energy)
    source = cast(StreamRandom, get_rng("card_random"))
    source.seed(9)
    reference = StreamRandom(9)
    count = energy + (2 if chemical_x else 0)
    ids = current_pools().candidates(["colorless"], pool_kind="combat")
    events = []
    game_state.add_action(LambdaAction(lambda: events.append(source.random_int(19))))

    card.on_play(enemies)
    assert source.counter == 0
    game_state.add_action(LambdaAction(lambda: events.append((source.random_int(19), len(hand), len(discard)))))
    game_state.action_queue.execute_next()
    assert events == [reference.random_int(19)]
    game_state.action_queue.execute_next()
    expected = [ids[reference.random_int(len(ids) - 1)] for _ in range(count)]
    assert source.export_state() == reference.export_state()
    assert len(hand) == hand_size and len(discard) == 0
    game_state.drive_actions()

    assert events[-1] == (reference.random_int(19), hand_size, 0)
    generated = hand[hand_size:] + discard
    assert [original_id(card) for card in generated] == expected
    for card, card_id in zip(generated, expected, strict=True):
        reference_card = definitions()[card_id].make_card()
        if upgraded:
            reference_card.upgrade()
        assert card.upgrade_level == reference_card.upgrade_level
        assert card._cost == reference_card._cost
        assert card.cost_until_end_of_turn == (0 if reference_card._cost >= 0 else None)
    assert source.export_state() == reference.export_state()


@pytest.mark.parametrize(("energy", "chemical_x", "generated"), [(0, False, 0), (0, True, 2), (3, False, 3)])
def test_transmutation_uses_energy_on_normal_play(energy, chemical_x, generated):
    player, _, _ = prepare()
    player.energy = energy
    if chemical_x:
        player.relics.append(ChemicalX())
    card = Transmutation()
    player.card_manager.piles["hand"].append(card)
    source = cast(StreamRandom, get_rng("card_random"))
    source.seed(4)

    game_state.add_action(PlayCardAction(card))
    game_state.drive_actions()

    assert player.energy == 0
    assert card in player.card_manager.piles["exhaust_pile"]
    assert len(player.card_manager.piles["hand"]) == generated
    assert source.counter == generated
