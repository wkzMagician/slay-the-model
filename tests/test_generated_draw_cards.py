import pytest

from actions.card import AddCardAction
from cards.colorless.beta import Beta
from cards.colorless.burn import Burn
from cards.colorless.expunger import Expunger
from cards.colorless.insight import Insight
from cards.colorless.omega import Omega
from cards.colorless.through_violence import ThroughViolence
from cards.ironclad.strike import Strike
from cards.watcher.alpha import Alpha
from cards.watcher.conjure_blade import ConjureBlade
from cards.watcher.evaluate import Evaluate
from cards.watcher.reach_heaven import ReachHeaven
from enemies.act3.orb_walker import OrbWalker
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from powers.definitions.study import StudyPower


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
