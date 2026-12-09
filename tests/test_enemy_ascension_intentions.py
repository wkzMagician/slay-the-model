"""Ascension boundaries for enemy intention previews and combat effects."""

import localization
import pytest

from engine.messages import DamageDealtMessage
from engine.random_streams import StreamRandom
from enemies.act1.acid_slime import AcidSlimeL, AcidSlimeM, AcidSlimeS
from enemies.act1.fungi_beast import FungiBeast
from enemies.act1.gremlin import SneakyGremlin
from enemies.act1.jaw_worm import JawWorm
from enemies.act1.louse import RedLouse
from enemies.act1.slaver import BlueSlaver, RedSlaver
from enemies.act1.the_guardian import TheGuardian
from enemies.act2.bronze_automaton import BronzeAutomaton
from enemies.act2.centurion import Centurion
from enemies.act2.chosen import Chosen
from enemies.act2.gremlin_leader import GremlinLeader
from enemies.act2.mugger import Mugger
from enemies.act2.mystic import Mystic
from enemies.act2.snake_plant import SnakePlant
from enemies.act2.the_collector import TheCollector
from enemies.act3.darkling import Darkling
from enemies.act3.exploder import Exploder
from enemies.act3.orb_walker import OrbWalker
from enemies.act3.the_maw import TheMaw
from tests.test_combat_utils import create_test_helper


def prepare_combat(enemy_type, ascension, *, ally=False):
    helper = create_test_helper()
    player = helper.create_player(hp=200, max_hp=200)
    state = helper.game_state
    state.ascension = ascension
    enemy = enemy_type()
    other = Mystic() if ally else None
    helper.start_combat([enemy, other] if other else [enemy], floor=20)
    state.drive_actions()
    return state, player, enemy, other


@pytest.mark.parametrize("is_hard", [False, True])
@pytest.mark.parametrize(("ascension", "damage", "strength", "block"), [
    (0, 11, 3, 6), (1, 11, 3, 6), (2, 12, 4, 6),
    (16, 12, 4, 6), (17, 12, 5, 9), (20, 12, 5, 9),
])
def test_jaw_worm_chomp_and_bellow_share_ascension_values(ascension, damage, strength, block, is_hard):
    state, player, worm, _ = prepare_combat(lambda: JawWorm(is_hard=is_hard), ascension)
    opening_strength = strength if is_hard else 0
    opening_block = block if is_hard else 0
    assert (worm.strength, worm.block) == (opening_strength, opening_block)

    bellow = worm.current_intention = worm.intentions["bellow"]
    assert bellow.description.kwargs == {"block": block, "strength_gain": strength}
    worm.execute_intention()
    state.drive_actions()
    assert (worm.strength, worm.block) == (opening_strength + strength, opening_block + block)
    assert worm.get_power("Strength").duration == -1

    chomp = worm.current_intention = worm.intentions["chomp"]
    assert chomp.get_base_damage() == damage
    assert chomp.description.kwargs["damage"] == damage + worm.strength
    before = player.hp
    worm.execute_intention()
    state.drive_actions()
    assert before - player.hp == damage + worm.strength


@pytest.mark.parametrize(("ascension", "gain"), [(0, 0), (16, 0), (17, 2), (20, 2)])
def test_darkling_harden_previews_and_applies_permanent_strength(ascension, gain, monkeypatch):
    state, player, darkling, _ = prepare_combat(Darkling, ascension)
    harden = darkling.current_intention = darkling.intentions["Harden"]
    expected_text = {
        "en": "Gain 12 Block and 2 Strength." if gain else "Gain 12 Block.",
        "zh": "获得 12 点格挡和 2 点力量。" if gain else "获得 12 点格挡。",
    }
    for language, text in expected_text.items():
        monkeypatch.setattr(localization, "current_language", language)
        assert harden.description.resolve() == text

    darkling.execute_intention()
    state.drive_actions()
    assert darkling.block == 12
    assert darkling.strength == gain

    nip = darkling.current_intention = darkling.intentions["Nip"]
    expected_damage = nip.get_base_damage() + gain
    if gain:
        strength = darkling.get_power("Strength")
        assert strength is not None and strength.duration == -1
        for _ in range(3):
            strength.on_turn_end()
        assert darkling.strength == gain and strength.duration == -1
    assert nip.description.kwargs["damage"] == expected_damage
    before = player.hp
    darkling.execute_intention()
    state.drive_actions()
    assert before - player.hp == expected_damage


@pytest.mark.parametrize("ally_count", [0, 1, 2])
def test_centurion_protect_uses_ai_rng_for_eligible_allies(ally_count):
    helper = create_test_helper()
    helper.create_player()
    state = helper.game_state
    state.ascension = 20
    centurion = Centurion()
    allies = [SnakePlant(), Mystic()][:ally_count]
    defeated = Mystic()
    escaping = Mugger()
    enemies = [centurion, defeated, *allies, escaping]
    helper.start_combat(enemies)
    state.drive_actions()

    centurion.current_intention = centurion.intentions["protect"]
    defeated.hp = 0
    escaping.current_intention = escaping.intentions["escape"]
    rng = state.random_streams["ai"]
    expected_rng = StreamRandom(7)
    rng.restore_state(expected_rng.export_state())
    target = allies[expected_rng.randint(0, ally_count - 1)] if allies else centurion
    initial_block = [enemy.block for enemy in enemies]

    centurion.execute_intention()
    state.drive_actions()

    assert rng.export_state() == expected_rng.export_state()
    assert [enemy.block - before for enemy, before in zip(enemies, initial_block, strict=True)] == [
        20 if enemy is target else 0 for enemy in enemies
    ]


@pytest.mark.parametrize("enemy_type,move,threshold,low,high,hits", [
    (AcidSlimeL, "corrosive_spit", 2, 11, 12, 1),
    (AcidSlimeL, "tackle", 2, 16, 18, 1),
    (AcidSlimeM, "corrosive_spit", 2, 7, 8, 1),
    (AcidSlimeM, "tackle", 2, 10, 12, 1),
    (AcidSlimeS, "tackle", 2, 3, 4, 1),
    (BlueSlaver, "stab", 2, 12, 13, 1),
    (BlueSlaver, "rake", 2, 7, 8, 1),
    (RedSlaver, "stab", 2, 13, 14, 1),
    (RedSlaver, "scrape", 2, 8, 9, 1),
    (SneakyGremlin, "sneaky_gremlin_stab", 2, 9, 10, 1),
    (TheGuardian, "fierce_bash", 4, 32, 36, 1),
    (TheGuardian, "roll_attack", 4, 9, 10, 1),
    (BronzeAutomaton, "Flail", 4, 7, 8, 2),
    (BronzeAutomaton, "Hyper Beam", 4, 45, 50, 1),
    (Centurion, "slash", 2, 12, 14, 1),
    (Centurion, "fury", 2, 6, 7, 3),
    (Chosen, "poke", 2, 5, 6, 2),
    (Chosen, "debilitate", 2, 10, 12, 1),
    (Chosen, "zap", 2, 18, 21, 1),
    (Mystic, "attack", 2, 8, 9, 1),
    (SnakePlant, "chomp_chomp", 2, 7, 8, 3),
    (Darkling, "Chomp", 2, 8, 9, 2),
    (Exploder, "Attack", 2, 9, 11, 1),
    (OrbWalker, "Laser", 2, 10, 11, 1),
    (OrbWalker, "Claw", 2, 15, 16, 1),
    (TheMaw, "Slam", 2, 25, 30, 1),
])
@pytest.mark.parametrize("at_threshold", [False, True])
def test_enemy_attack_boundary(enemy_type, move, threshold, low, high, hits, at_threshold, monkeypatch):
    ascension = threshold if at_threshold else threshold - 1
    expected = high if at_threshold else low
    state, player, enemy, _ = prepare_combat(enemy_type, ascension)
    enemy.current_intention = enemy.intentions[move]
    preview = enemy.current_intention.description
    assert preview.kwargs["damage"] == expected
    assert str(expected) in preview.resolve()
    if hits > 1:
        assert preview.kwargs["hits"] == hits

    dealt = []
    publish = state.publish_message

    def observe(message, **kwargs):
        if isinstance(message, DamageDealtMessage) and message.source is enemy:
            dealt.append(message.amount)
        return publish(message, **kwargs)

    monkeypatch.setattr(state, "publish_message", observe)
    hp_before = player.hp
    enemy.execute_intention()
    state.drive_actions()
    assert dealt == [expected] * hits
    assert hp_before - player.hp == expected * hits


@pytest.mark.parametrize("enemy_type,move,threshold,low,high,preview_key,effects,target", [
    (FungiBeast, "grow", 2, 3, 4, "strength_gain", ("StrengthPower",), "enemy"),
    (FungiBeast, "grow", 17, 4, 5, "strength_gain", ("StrengthPower",), "enemy"),
    (RedLouse, "grow", 17, 3, 4, "strength_gain", ("StrengthPower",), "enemy"),
    (BlueSlaver, "rake", 17, 1, 2, "amount", ("WeakPower",), "player"),
    (RedSlaver, "scrape", 17, 1, 2, "amount", ("VulnerablePower",), "player"),
    (TheGuardian, "defensive_mode", 19, 3, 4, "amount", ("SharpHidePower",), "enemy"),
    (BronzeAutomaton, "Boost", 4, 3, 4, "strength_gain", ("StrengthPower",), "enemy"),
    (BronzeAutomaton, "Boost", 9, 9, 12, "block", ("block",), "enemy"),
    (Centurion, "protect", 17, 15, 20, "block", ("block",), "ally"),
    (GremlinLeader, "Encourage", 3, 3, 4, "strength_gain", ("StrengthPower",), "ally"),
    (GremlinLeader, "Encourage", 18, 4, 5, "strength_gain", ("StrengthPower",), "ally"),
    (GremlinLeader, "Encourage", 18, 6, 10, "block", ("block",), "ally"),
    (Mystic, "buff", 2, 2, 3, "strength_gain", ("StrengthPower",), "ally"),
    (Mystic, "buff", 17, 3, 4, "strength_gain", ("StrengthPower",), "ally"),
    (Mystic, "heal", 17, 16, 20, "heal", ("hp",), "ally"),
    (Mystic, "heal", 17, 16, 20, "heal", ("hp",), "enemy"),
    (TheCollector, "Buff", 19, 18, 23, "block", ("block",), "enemy"),
    (TheMaw, "Roar", 17, 3, 5, "amount", ("WeakPower", "FrailPower"), "player"),
    (TheMaw, "Drool", 17, 3, 5, "strength_gain", ("StrengthPower",), "enemy"),
])
@pytest.mark.parametrize("at_threshold", [False, True])
def test_enemy_effect_boundary(enemy_type, move, threshold, low, high, preview_key, effects, target, at_threshold):
    ascension = threshold if at_threshold else threshold - 1
    expected = high if at_threshold else low
    state, player, enemy, ally = prepare_combat(enemy_type, ascension, ally=target == "ally")
    recipient = {"enemy": enemy, "player": player, "ally": ally}[target]
    assert recipient is not None
    if "hp" in effects:
        recipient.hp -= 25
    enemy.current_intention = enemy.intentions[move]
    preview = enemy.current_intention.description
    assert preview.kwargs[preview_key] == expected
    assert str(expected) in preview.resolve()

    def read_effect(effect):
        if effect == "hp":
            return recipient.hp
        if effect == "block":
            return recipient.block
        return sum(power.amount for power in recipient.powers if type(power).__name__ == effect)

    before = [read_effect(effect) for effect in effects]
    enemy.execute_intention()
    state.drive_actions()
    assert [read_effect(effect) - initial for effect, initial in zip(effects, before, strict=True)] == [
        expected
    ] * len(effects)
