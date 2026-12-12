"""Life-roll parameters at ascension boundaries and in encounter factories."""
import pytest

from enemies.act1.gremlin import SneakyGremlin
from enemies.act1.jaw_worm import JawWorm
from enemies.act1.slaver import BlueSlaver, RedSlaver
from enemies.act2.bronze_automaton import BronzeAutomaton
from enemies.act2.bronze_automaton_intentions import SpawnOrbs
from enemies.act2.bronze_orb import BronzeOrb
from enemies.act2.centurion import Centurion
from enemies.act2.chosen import Chosen
from enemies.act2.gremlin_leader import GremlinLeader
from enemies.act2.mystic import Mystic
from enemies.act2.shelled_parasite import ShelledParasite
from enemies.act2.snake_plant import SnakePlant
from enemies.act2.taskmaster import Taskmaster
from enemies.act3.exploder import Exploder
from enemies.act3.giant_head import GiantHead
from enemies.act3.repulsor import Repulsor
from enemies.act3.spiker import Spiker
from enemies.act3.spire_growth import SpireGrowth
from engine.combat import Combat
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from map import encounter_pool


CASES = [
    (SneakyGremlin, 7, (10, 14), (11, 15)),
    (JawWorm, 7, (40, 44), (42, 46)),
    (BlueSlaver, 7, (46, 50), (48, 52)),
    (RedSlaver, 7, (46, 50), (48, 52)),
    (Centurion, 7, (76, 80), (78, 83)),
    (Chosen, 7, (95, 99), (98, 103)),
    (Mystic, 7, (48, 56), (50, 58)),
    (ShelledParasite, 7, (68, 72), (70, 75)),
    (SnakePlant, 7, (75, 79), (78, 82)),
    (Exploder, 7, (30, 30), (30, 35)),
    (Repulsor, 7, (29, 35), (31, 38)),
    (Spiker, 7, (42, 56), (44, 60)),
    (SpireGrowth, 7, (170, 170), (190, 190)),
    (GremlinLeader, 8, (140, 148), (145, 155)),
    (Taskmaster, 8, (54, 60), (57, 64)),
    (GiantHead, 8, (500, 500), (520, 520)),
    (BronzeOrb, 9, (52, 58), (54, 60)),
]


@pytest.mark.parametrize("factory,threshold,low,high", CASES)
@pytest.mark.parametrize("offset", [-1, 0, "A20"])
@pytest.mark.parametrize("seed", [0, 1, 523, 65535])
def test_enemy_health_consumes_original_constructor_rolls(factory, threshold, low, high, offset, seed, monkeypatch):
    game_state.ascension = 20 if offset == "A20" else threshold + offset
    hp_rng = game_state.random_streams["monster_hp"]
    hp_rng.seed(seed)
    original = hp_rng.randint
    calls = []

    def trace(start, end):
        calls.append((start, end))
        return original(start, end)

    monkeypatch.setattr(hp_rng, "randint", trace)
    bounds = high if game_state.ascension >= threshold else low
    expected_calls = [low, bounds] if factory is BronzeOrb else [bounds]
    reference = StreamRandom(seed)
    expected_hp = [reference.random_int(*interval) for interval in expected_calls][-1]

    enemy = factory()

    assert enemy.hp == enemy.max_hp == expected_hp
    assert calls == expected_calls
    assert hp_rng.export_state() == reference.export_state()
    assert hp_rng.random_int(1000) == reference.random_int(1000)


def test_sneaky_gremlin_keeps_explicit_health_override():
    game_state.ascension = 20
    assert SneakyGremlin(hp_range=(3, 3)).max_hp == 3


@pytest.mark.parametrize("ascension", [0, 6, 7, 8, 20])
def test_slavers_use_their_own_health_brackets_at_their_encounter_positions(ascension):
    game_state.ascension = ascension
    rng = game_state.random_streams["monster_hp"]
    rng.seed(523)
    reference = StreamRandom(523)
    bounds = (48, 52) if ascension >= 7 else (46, 50)
    blue_hp = reference.random_int(*bounds)
    taskmaster_hp = reference.random_int(*((57, 64) if ascension >= 8 else (54, 60)))
    red_hp = reference.random_int(*bounds)

    blue, taskmaster, red = encounter_pool._create_taskmaster()

    assert isinstance(blue, BlueSlaver) and blue.max_hp == blue_hp
    assert isinstance(taskmaster, Taskmaster) and taskmaster.max_hp == taskmaster_hp
    assert isinstance(red, RedSlaver) and red.max_hp == red_hp
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("ascension", [6, 7, 8, 20])
def test_gremlin_leader_factory_draws_minion_health_before_leader_health(ascension):
    game_state.ascension = ascension
    game_state.random_streams["misc"].seed(15)  # Two Sneaky Gremlins.
    rng = game_state.random_streams["monster_hp"]
    rng.seed(523)
    reference = StreamRandom(523)
    sneaky_bounds = (11, 15) if ascension >= 7 else (10, 14)
    leader_bounds = (145, 155) if ascension >= 8 else (140, 148)

    left, right, leader = encounter_pool._create_gremlin_leader()

    assert isinstance(left, SneakyGremlin) and left.max_hp == reference.random_int(*sneaky_bounds)
    assert isinstance(right, SneakyGremlin) and right.max_hp == reference.random_int(*sneaky_bounds)
    assert isinstance(leader, GremlinLeader) and leader.max_hp == reference.random_int(*leader_bounds)
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("ascension", [8, 9, 20])
def test_automaton_summons_consume_two_health_rolls_per_orb_in_formation_order(ascension):
    game_state.ascension = ascension
    automaton = BronzeAutomaton()
    combat = game_state.combat = Combat([automaton])
    hp_rng = game_state.random_streams["monster_hp"]
    hp_rng.seed(523)
    reference = StreamRandom(523)
    bounds = (54, 60) if ascension >= 9 else (52, 58)
    expected = []
    for _ in range(2):
        reference.random_int(52, 58)
        expected.append(reference.random_int(*bounds))

    SpawnOrbs(automaton).execute()
    assert hp_rng.export_state() == reference.export_state()
    assert game_state.drive_actions() is None

    orbs = [enemy for enemy in combat.enemies if isinstance(enemy, BronzeOrb)]
    assert [enemy.formation_position for enemy in orbs] == [-300, 200]
    assert [enemy.max_hp for enemy in orbs] == expected
    assert hp_rng.export_state() == reference.export_state()
