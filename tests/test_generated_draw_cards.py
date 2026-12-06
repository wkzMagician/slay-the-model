import pytest

from actions.card import AddCardAction, DrawCardsAction
from actions.combat_damage import DealDamageAction
from cards.colorless.beta import Beta
from cards.colorless.burn import Burn
from cards.colorless.dazed import Dazed
from cards.colorless.expunger import Expunger
from cards.colorless.insight import Insight
from cards.colorless.omega import Omega
from cards.colorless.slimed import Slimed
from cards.colorless.through_violence import ThroughViolence
from cards.colorless.void import Void
from cards.colorless.wound import Wound
from cards.ironclad.strike import Strike
from cards.watcher.alpha import Alpha
from cards.watcher.conjure_blade import ConjureBlade
from cards.watcher.evaluate import Evaluate
from cards.watcher.reach_heaven import ReachHeaven
from enemies.act3.awakened_one import AwakenedOne
from enemies.act3.dagger import Dagger
from enemies.act3.deca import Deca
from enemies.act3.orb_walker import OrbWalker
from enemies.act4.corrupt_heart import CorruptHeart
from engine.combat import Combat
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from potions.global_potions import FairyInABottle
from powers.definitions.study import StudyPower
from utils.result_types import GameTerminalState


@pytest.mark.parametrize(("hp", "block", "fairy", "hp_after_hits", "dazed_count"), [
    (40, 24, False, [40, 40], 2),
    (40, 0, False, [28, 16], 2),
    (1, 0, False, [0, 0], 0),
    (13, 0, False, [1, 0], 0),
    (1, 0, True, [30, 18], 2),
])
def test_deca_beam_adds_dazed_only_after_surviving_both_hits(monkeypatch, hp, block, fairy, hp_after_hits, dazed_count):
    monkeypatch.setattr(game_state, "ascension", 20)
    player = game_state.player
    player.max_hp = 100
    enemy = Deca()
    combat = Combat(enemies=[enemy])
    combat._init_combat()
    game_state.drive_actions()
    player.hp, player.block = hp, block
    if fairy:
        player.potions.append(FairyInABottle())
    discard = player.card_manager.get_pile("discard_pile")
    hits = []
    damage = DealDamageAction.execute
    rng = game_state.random_streams["card_random"]
    before = rng.export_state()

    def observe(action):
        assert not discard
        damage(action)
        hits.append(player.hp)

    monkeypatch.setattr(DealDamageAction, "execute", observe)
    enemy.intentions["Beam"].execute()
    game_state.drive_actions()

    assert hits == hp_after_hits
    assert len(discard) == dazed_count and all(isinstance(card, Dazed) for card in discard)
    assert player.is_dead() == (dazed_count == 0)
    assert rng.export_state() == before


@pytest.mark.parametrize("pile_size,hp,fairy", [(0, 40, False), (1, 40, False), (4, 40, False),
                                               (4, 1, False), (4, 1, True)])
def test_sludge_inserts_void_only_after_surviving_damage(pile_size, hp, fairy):
    player = game_state.player
    player.max_hp = 100
    enemy = AwakenedOne()
    combat = Combat(enemies=[enemy])
    combat._init_combat()
    game_state.drive_actions()
    enemy._phase = 2
    player.hp, player.block = hp, 0
    if fairy:
        player.potions.append(FairyInABottle())
    draw = player.card_manager.get_pile("draw_pile")
    before = [Strike() for _ in range(pile_size)]
    draw[:] = before
    rng = game_state.random_streams["card_random"]
    reference = StreamRandom(78)
    rng.restore_state(reference.export_state())

    enemy.intentions["Sludge"].execute()
    game_state.drive_actions()

    if hp == 1 and not fairy:
        assert player.is_dead()
        assert draw == before
    else:
        index = reference.randint(0, pile_size - 1) if pile_size else 0
        assert isinstance(draw[index], Void)
        assert draw[:index] + draw[index + 1:] == before
        draw[:] = [draw[index]]
        player.energy = 3
        DrawCardsAction(1).execute()
        game_state.drive_actions()
        assert player.energy == 2
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("pile_size", [0, 1, 4])
def test_heart_debilitate_inserts_statuses_in_order_before_next_draw(pile_size):
    player = game_state.player
    enemy = CorruptHeart()
    combat = Combat(enemies=[enemy])
    combat._init_combat()
    game_state.drive_actions()
    draw = player.card_manager.get_pile("draw_pile")
    hand = player.card_manager.get_pile("hand")
    draw[:] = [Strike() for _ in range(pile_size)]
    hand.clear()
    rng = game_state.random_streams["card_random"]
    reference = StreamRandom(78)
    rng.restore_state(reference.export_state())
    expected = [type(card) for card in draw]
    for status in (Dazed, Slimed, Wound, Burn, Void):
        index = reference.randint(0, len(expected) - 1) if expected else 0
        expected.insert(index, status)

    enemy.intentions["Debilitate"].execute()
    game_state.drive_actions()

    assert [type(card) for card in draw] == expected
    assert rng.export_state() == reference.export_state()
    top = draw[-1]
    DrawCardsAction(1).execute()
    game_state.drive_actions()
    assert hand == [top]
    assert [type(card) for card in draw] == expected[:-1]
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("pile_size", [0, 4])
@pytest.mark.parametrize(("producer", "generated"), [
    (Evaluate, Insight),
    (ReachHeaven, ThroughViolence),
    (Alpha, Beta),
    (Beta, Omega),
    (ConjureBlade, Expunger),
    (StudyPower, Insight),
])
def test_generated_card_uses_card_random(producer, generated, pile_size):
    draw = game_state.player.card_manager.get_pile("draw_pile")
    draw[:] = [Strike() for _ in range(pile_size)]
    before = list(draw)
    rng = game_state.random_streams["card_random"]
    reference = StreamRandom(78)
    rng.restore_state(reference.export_state())
    expected_index = reference.randint(0, pile_size - 1) if pile_size else 0

    if producer is StudyPower:
        StudyPower(amount=1, owner=game_state.player).on_turn_end()
    else:
        producer().on_play([OrbWalker()])
    game_state.drive_actions()

    assert isinstance(draw[expected_index], generated)
    assert draw[:expected_index] + draw[expected_index + 1:] == before
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("pile_size", [0, 4])
def test_laser_deals_damage_before_adding_burns(monkeypatch, pile_size):
    player = game_state.player
    draw = player.card_manager.get_pile("draw_pile")
    discard = player.card_manager.get_pile("discard_pile")
    draw[:] = [Strike() for _ in range(pile_size)]
    discard[:] = [Strike()]
    before = list(draw)
    rng = game_state.random_streams["card_random"]
    reference = StreamRandom(78)
    rng.restore_state(reference.export_state())
    expected_index = reference.randint(0, pile_size - 1) if pile_size else 0
    enemy = OrbWalker()
    laser = enemy.intentions["Laser"]
    hp_after_attack = player.hp - laser.base_damage
    original = AddCardAction.execute

    def observe(action):
        assert player.hp == hp_after_attack
        original(action)

    monkeypatch.setattr(AddCardAction, "execute", observe)
    laser.execute()
    assert draw == before and len(discard) == 1
    game_state.drive_actions()

    assert isinstance(draw[expected_index], Burn)
    assert draw[:expected_index] + draw[expected_index + 1:] == before
    assert len(discard) == 2 and isinstance(discard[-1], Burn)
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize(("hp", "block"), [(40, 0), (40, 9), (1, 0)])
def test_dagger_wound_is_added_after_nonlethal_damage(monkeypatch, hp, block):
    player = game_state.player
    enemy = Dagger()
    combat = Combat(enemies=[enemy])
    combat._init_combat()
    game_state.drive_actions()
    player.hp, player.block = hp, block
    discard = player.card_manager.get_pile("discard_pile")
    prior_card = Strike()
    discard[:] = [prior_card]
    original_damage = DealDamageAction.execute
    original_add = AddCardAction.execute
    order = []
    rng = game_state.random_streams["card_random"]
    rng_before = rng.export_state()

    def observe_damage(action):
        assert discard == [prior_card]
        original_damage(action)
        assert discard == [prior_card]
        order.append("damage")

    def observe_add(action):
        assert order == ["damage"]
        assert action.source == "enemy"
        original_add(action)
        order.append("wound")

    monkeypatch.setattr(DealDamageAction, "execute", observe_damage)
    monkeypatch.setattr(AddCardAction, "execute", observe_add)
    assert enemy.current_intention is enemy.intentions["Wound"]
    result = combat.execute_enemy_phase()

    assert player.hp == max(0, hp - (9 - block))
    assert player.block == 0
    if player.is_dead():
        assert result == GameTerminalState.GAME_LOSE
        assert order == ["damage"]
        assert discard == [prior_card]
    else:
        assert result is None
        assert order == ["damage", "wound"]
        assert discard[0] is prior_card and isinstance(discard[-1], Wound) and len(discard) == 2
    assert rng.export_state() == rng_before
