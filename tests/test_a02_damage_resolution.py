"""A02: damage-stage and observer regressions through native actions."""
import pytest

from actions.combat_damage import DealDamageAction, LoseHPAction
from cards.colorless.shiv import Shiv
from cards.ironclad.bloodletting import Bloodletting
from cards.ironclad.defend import Defend
from cards.ironclad.heavy_blade import HeavyBlade
from cards.ironclad.strike import Strike
from cards.ironclad.sword_boomerang import SwordBoomerang
from cards.ironclad.twin_strike import TwinStrike
from cards.watcher.wallop import Wallop
from enemies.act1.cultist import Cultist
from enemies.act1.gremlin import MadGremlin
from engine.game_state import game_state
from events.shining_light import ShiningLight
from events.wing_statue import WingStatue
from events.world_of_goop import WorldOfGoop
from powers.definitions.buffer import BufferPower
from powers.definitions.intangible import IntangiblePower
from powers.definitions.plated_armor import PlatedArmorPower
from powers.definitions.rupture import RupturePower
from powers.definitions.sharp_hide import SharpHidePower
from powers.definitions.slow import SlowPower
from powers.definitions.strength import StrengthPower
from powers.definitions.talk_to_the_hand import TalkToTheHandPower
from powers.definitions.vulnerable import VulnerablePower
from powers.definitions.weak import WeakPower
from relics.global_relics.common import TheBoot
from relics.global_relics.event import OddMushroom
from relics.global_relics.rare import Torii, TungstenRod
from relics.global_relics.shop import HandDrill
from relics.global_relics.uncommon import PaperPhrog
from tests.test_a01_permanent_cards import enter_event
from tests.test_combat_utils import create_test_helper
from tests.test_postcombat_action_cleanup import play, setup_combat
from utils.dynamic_values import resolve_card_damage
from utils.types import DamageType


def hit(source, target, amount, damage_type=DamageType.PHYSICAL):
    game_state.add_action(DealDamageAction(amount, target=target, source=source, damage_type=damage_type))
    game_state.drive_actions()


@pytest.mark.parametrize("hp,block,expected", [(1, 0, 1), (5, 0, 5), (35, 0, 9), (35, 9, 0)])
def test_wallop_reads_actual_hp_lost_even_on_final_hit(hp, block, expected):
    enemy = Cultist()
    helper = setup_combat(enemy)
    enemy.hp = hp
    enemy.block = block
    play(helper, Wallop())
    assert game_state.player.block == expected


@pytest.mark.parametrize("damage,block,expected", [(8, 4, 1), (5, 2, 1), (5, 5, 0), (8, 2, 6)])
def test_torii_modifies_only_unblocked_attack_damage(damage, block, expected):
    enemy = Cultist()
    setup_combat(enemy)
    player = game_state.player
    player.relics = [Torii()]
    player.block = block
    hit(enemy, player, damage)
    assert (40 - player.hp, player.block) == (expected, 0)


def test_torii_buffer_and_rod_apply_in_settlement_order():
    enemy = Cultist()
    setup_combat(enemy)
    player = game_state.player
    player.relics = [TungstenRod(), Torii()]
    buffer = BufferPower(amount=1, owner=player)
    player.add_power(buffer)
    LoseHPAction(amount=0, target=player).execute()
    assert buffer.amount == 1

    player.block = 4
    hit(enemy, player, 8)
    assert (player.hp, player.block, buffer.amount) == (40, 0, 0)
    hit(enemy, player, 4)
    assert player.hp == 40
    hit(enemy, player, 6)
    LoseHPAction(amount=3, target=player).execute()
    assert player.hp == 33


@pytest.mark.parametrize("block,condition,expected", [
    (3, None, 5), (4, None, 0), (5, None, 0),
    (0, "intangible", 5), (0, "weak", 5), (0, "zero", 0),
])
def test_boot_follows_block_and_live_defenses(block, condition, expected):
    enemy = Cultist()
    helper = setup_combat(enemy)
    player = game_state.player
    player.relics = [TheBoot()]
    enemy.block = block
    card = Shiv()
    if condition == "intangible":
        enemy.add_power(IntangiblePower(amount=1, owner=enemy))
    elif condition == "weak":
        player.add_power(WeakPower(amount=1, owner=player))
    elif condition == "zero":
        player.add_power(StrengthPower(amount=-4, owner=player))
    before = enemy.hp
    assert resolve_card_damage(card, enemy) <= 4
    play(helper, card)
    assert before - enemy.hp == expected
    assert enemy.block == max(block - 4, 0)


def test_vulnerable_relics_set_the_multiplier_before_rounding():
    enemy = Cultist()
    helper = setup_combat(enemy)
    player = game_state.player
    player.relics = [PaperPhrog(), OddMushroom()]
    enemy.add_power(VulnerablePower(amount=2, owner=enemy))
    player.add_power(VulnerablePower(amount=2, owner=player))
    before = enemy.hp
    play(helper, Shiv())
    hit(enemy, player, 7)
    assert (before - enemy.hp, 40 - player.hp) == (7, 8)


@pytest.mark.parametrize("event, block, selections", [
    (ShiningLight, 0, ([0],)),
    (WorldOfGoop, 7, ([0],)),
    (WingStatue, 3, ([0], [0])),
])
def test_normal_event_damage_uses_block_and_torii(monkeypatch, event, block, selections):
    player = game_state.player
    player.max_hp = player.hp = 20
    player.block = block
    player.deck = [Strike(), Defend()]
    player.relics = [Torii()]
    enter_event(monkeypatch, event(), *selections)
    assert player.hp == 19
    assert player.block == 0


@pytest.mark.parametrize("ascension,expected", [(0, 1), (17, 2)])
def test_mad_gremlin_reacts_to_actual_attack_hp_loss(ascension, expected):
    helper = create_test_helper()
    helper.create_player()
    game_state.ascension = ascension
    gremlin = MadGremlin(hp_range=(50, 50))
    helper.start_combat([gremlin])
    player = game_state.player
    angry = gremlin.get_power("Angry")
    assert angry is not None and angry.amount == expected
    gremlin.block = 6
    hit(player, gremlin, 6)
    hit(player, gremlin, 2, DamageType.THORNS)
    assert gremlin.strength == 0
    hit(player, gremlin, 5)
    assert gremlin.strength == expected


@pytest.mark.parametrize("defense", ["block", "buffer", "hit"])
def test_talk_to_the_hand_awards_on_a_hit_regardless_of_hp_loss(defense):
    enemy = Cultist()
    helper = setup_combat(enemy)
    enemy.add_power(TalkToTheHandPower(amount=3, owner=enemy))
    if defense == "block":
        enemy.block = 6
    elif defense == "buffer":
        enemy.add_power(BufferPower(amount=1, owner=enemy))
    play(helper, Strike())
    assert game_state.player.block == 3


def test_plated_armor_only_changes_for_the_attack_target():
    enemy = Cultist()
    setup_combat(enemy)
    player = game_state.player
    armor = PlatedArmorPower(amount=5, owner=enemy)
    enemy.add_power(armor)
    hit(enemy, player, 6)
    assert armor.amount == 5
    enemy.block = 5
    hit(player, enemy, 5)
    assert armor.amount == 5
    hit(player, enemy, 5)
    assert armor.amount == 4


@pytest.mark.parametrize("block,expected", [(0, False), (3, True), (4, True), (5, False)])
def test_hand_drill_requires_a_block_break_including_an_exact_hit(block, expected):
    enemy = Cultist()
    helper = setup_combat(enemy)
    game_state.player.relics = [HandDrill()]
    enemy.block = block
    play(helper, Shiv())
    applied = enemy.get_power("Vulnerable")
    assert (applied is not None) is expected
    if applied:
        assert applied.amount == 2


def test_rupture_requires_actual_self_hp_loss_even_without_a_card():
    enemy = Cultist()
    helper = setup_combat(enemy)
    player = game_state.player
    player.add_power(RupturePower(amount=2, owner=player))
    hit(player, enemy, 4)
    game_state.add_actions([
        LoseHPAction(amount=3, target=player, source=enemy),
        LoseHPAction(amount=0, target=player, source=player),
    ])
    game_state.drive_actions()
    assert player.strength == 0
    play(helper, Bloodletting())
    assert player.strength == 2
    game_state.add_action(LoseHPAction(amount=3, target=player, source=player))
    game_state.drive_actions()
    assert player.strength == 4


@pytest.mark.parametrize("card_type,first,second", [(HeavyBlade, 14, 15), (SwordBoomerang, 30, 33)])
def test_slow_increases_after_this_cards_damage(card_type, first, second):
    enemy = Cultist()
    helper = setup_combat(enemy)
    if card_type is SwordBoomerang:
        # Ensure the 10% step is visible on each dynamically calculated hit.
        game_state.player.add_power(StrengthPower(amount=7, owner=game_state.player))
    enemy._max_hp = 500
    enemy.hp = 500
    slow = SlowPower(amount=0, owner=enemy)
    enemy.add_power(slow)
    play(helper, card_type())
    assert (500 - enemy.hp, slow.amount) == (first, 1)
    play(helper, card_type())
    assert (500 - enemy.hp, slow.amount) == (first + second, 2)


def test_sharp_hide_triggers_once_for_attack_against_another_enemy(monkeypatch):
    other, holder = Cultist(), Cultist()
    helper = setup_combat(other, holder)
    holder.add_power(SharpHidePower(amount=3, owner=holder))
    monkeypatch.setattr(game_state, "_resolve_debug_selection", lambda request: [0])
    before = holder.hp
    play(helper, Defend())
    assert game_state.player.hp == 40
    game_state.player.block = 0
    play(helper, TwinStrike())
    assert holder.hp == before
    assert game_state.player.hp == 37
