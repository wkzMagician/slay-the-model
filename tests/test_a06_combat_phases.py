"""A06: startup and end-turn phases, relic counters and enemy state."""

from typing import cast

import pytest

from actions.combat_damage import DealDamageAction, LoseHPAction
from actions.combat_status import ApplyPowerAction, RemovePowerAction
from cards.colorless.burn import Burn
from cards.colorless.omega import Omega
from cards.defect.rebound import Rebound
from cards.ironclad.defend import Defend
from cards.ironclad.flame_barrier import FlameBarrier
from cards.ironclad.metallicize import Metallicize
from cards.ironclad.strike import Strike
from cards.silent.survivor import Survivor
from cards.watcher.like_water import LikeWater
from cards.watcher.vault import Vault
from enemies.act1.cultist import Cultist
from enemies.act1.gremlin import MadGremlin, ShieldGremlin
from enemies.act2.byrd import Byrd
from enemies.act2.shelled_parasite import ShelledParasite
from enemies.act2.the_collector import TorchHead
from enemies.act3.spire_growth import SpireGrowth
from enemies.act3.time_eater import TimeEater
from engine.game_state import game_state
from engine.messages import AnyHpLostMessage, BlockGainedMessage, CardDrawnMessage, DamageResolvedMessage, PowerAppliedMessage
from engine.random_streams import StreamRandom, get_rng
from orbs.frost import FrostOrb
from potions.global_potions import DuplicationPotion, FairyInABottle
from relics.character.ironclad import OrangePellets
from relics.character.silent import HoveringKite
from relics.global_relics.boss import SacredBark
from relics.global_relics.common import Anchor, AncientTeaSet, BagOfPreparation, Lantern, OddlySmoothStone, Vajra
from relics.global_relics.uncommon import HornCleat, SelfFormingClay
from tests.test_a04_power_lifecycle import end_round, run, stacks, start_turn, use
from tests.test_a05_block_and_cleanup import observe_messages, play_from_empty_hand
from tests.test_combat_choice_protocols import play, prepare
from tests.test_opening_draw_protocol import first_decision, prepare as prepare_opening
from utils.result_types import GameTerminalState
from utils.types import DamageType, StatusType


def test_orange_pellets_requires_all_types_within_one_turn():
    player, combat = prepare()
    player.relics.append(OrangePellets())
    start_turn(combat)
    play_from_empty_hand(Strike())
    play_from_empty_hand(Defend())
    end_round(combat)
    start_turn(combat)
    run(ApplyPowerAction("Weak", player, amount=2))
    play_from_empty_hand(Metallicize())
    assert player.has_power("Weak")
    play_from_empty_hand(Strike())
    assert player.has_power("Weak")
    play_from_empty_hand(Defend())
    assert not player.has_power("Weak")


def test_horn_cleat_awards_fourteen_only_on_second_turn():
    player, combat, _ = prepare_opening([Defend() for _ in range(20)], [HornCleat()])
    first_decision(combat)
    assert player.block == 0
    end_round(combat)
    start_turn(combat)
    assert player.block == 14
    end_round(combat)
    start_turn(combat)
    assert player.block == 0


@pytest.mark.parametrize("losses", [0, 1, 2, 3])
def test_clay_accumulates_each_hp_loss_and_clears_pending_next_turn(losses):
    player, combat = prepare()
    enemy = combat.enemies[0]
    player.relics.append(SelfFormingClay())
    start_turn(combat)
    run(LoseHPAction(1, target=enemy))
    for _ in range(losses):
        run(LoseHPAction(1, target=player))
    end_round(combat)
    start_turn(combat)
    assert player.block == 3 * losses
    end_round(combat)
    start_turn(combat)
    assert player.block == 0


def test_first_manual_discard_in_each_turn_triggers_hovering_kite():
    player, combat = prepare("silent")
    player.relics.append(HoveringKite())
    start_turn(combat)
    player.energy = 3
    for _ in range(2):
        for expected in (3, 2):
            survivor = Survivor()
            player.card_manager.piles["hand"] = [survivor, Defend()]
            play(survivor)
            assert player.energy == expected
        player.card_manager.piles["hand"] = [Defend()]
        end_round(combat)
        start_turn(combat)


@pytest.mark.parametrize("reverse", [False, True])
def test_opening_top_relics_settle_before_draw_and_anchor_after_it(reverse, monkeypatch):
    tea = AncientTeaSet()
    tea.is_rest_last_room = True
    relics = [Anchor(), Vajra(), BagOfPreparation(), OddlySmoothStone(), Lantern(), tea]
    if reverse:
        relics.reverse()
    player, combat, observed = prepare_opening([Defend() for _ in range(20)], relics)
    draw_state = []
    power_order = []
    publish = game_state.publish_message

    def record(message, **kwargs):
        if isinstance(message, CardDrawnMessage):
            draw_state.append((player.energy, stacks(player, "Strength"), stacks(player, "Dexterity"), player.block))
        if isinstance(message, PowerAppliedMessage):
            power_order.append((message.power.idstr, player.energy))
        return publish(message, **kwargs)

    monkeypatch.setattr(game_state, "publish_message", record)
    first_decision(combat)
    names = ["StrengthPower", "DexterityPower"] if reverse else ["DexterityPower", "StrengthPower"]
    assert power_order == [(name, 6) for name in names]
    assert draw_state == [(6, 1, 1, 0)] * 5 + [(6, 1, 1, 0 if reverse else 10)] * 2
    assert player.block == 10 and player.energy == 6 and len(observed.draws) == 7
    assert not tea.is_rest_last_room


@pytest.mark.parametrize("bark,initial", [(False, 1), (True, 2)])
def test_duplication_loses_one_charge_after_enemy_phase(bark, initial):
    player, combat = prepare()
    if bark:
        player.relics.append(SacredBark())
    use(DuplicationPotion(), player)
    assert combat._end_player_phase() is None
    assert stacks(player, "Duplication") == initial
    enemy = combat.enemies[0]
    enemy.current_intention = enemy.intentions["attack"]
    assert combat.execute_enemy_phase() is None
    assert stacks(player, "Duplication") == initial - 1
    before = enemy.hp
    start_turn(combat)
    play_from_empty_hand(Strike())
    assert before - enemy.hp == 6 * initial


@pytest.mark.parametrize("upgraded,reflect", [(False, 4), (True, 6)])
@pytest.mark.parametrize("blocked", [False, True])
def test_flame_barrier_reflects_only_until_next_player_turn(upgraded, reflect, blocked):
    player, combat = prepare()
    start_turn(combat)
    enemy = combat.enemies[0]
    before = enemy.hp
    play_from_empty_hand(FlameBarrier(), upgraded=upgraded)
    if not blocked:
        player.block = 0
    assert combat._end_player_phase() is None
    assert stacks(player, "Flame Barrier") == reflect
    enemy.current_intention = enemy.intentions["attack"]
    assert combat.execute_enemy_phase() is None
    assert before - enemy.hp == reflect
    start_turn(combat)
    assert not player.has_power("Flame Barrier")
    enemy.current_intention = enemy.intentions["attack"]
    end_round(combat, idle=False)
    assert before - enemy.hp == reflect


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("used", [False, True])
def test_rebound_expires_if_unused_and_still_returns_the_same_turn_card(upgraded, used):
    player, combat = prepare("defect")
    start_turn(combat)
    player.energy = 6
    play_from_empty_hand(Rebound(), upgraded=upgraded)
    assert player.has_power("Rebound")
    card = Defend()
    if not used:
        end_round(combat)
        start_turn(combat)
        assert not player.has_power("Rebound")
    play_from_empty_hand(card)
    assert player.card_manager.get_card_location(card) == ("draw_pile" if used else "discard_pile")


@pytest.mark.parametrize("enemy_type,power_name,later", [
    (Byrd, "FlyingPower", "headbutt"),
    (ShelledParasite, "PlatedArmorPower", "double_strike"),
])
@pytest.mark.parametrize("amount", [1, 2, 3])
def test_explicit_removal_transitions_once_and_only_on_target(enemy_type, power_name, later, amount):
    _, combat = prepare()
    target, other = enemy_type(), enemy_type()
    combat.enemies[:] = [target, other]
    for enemy in combat.enemies:
        enemy.on_combat_start(game_state.current_floor)
    selected = target.get_power(power_name)
    selected.amount = amount
    other_intent = other.current_intention
    run(RemovePowerAction(power_name, target, is_buff=True))
    assert target.get_power(power_name) is None
    assert target.current_intention is target.intentions["stunned"]
    assert other.has_power(power_name) and other.current_intention is other_intent
    target.current_intention = target.intentions[later]
    run(RemovePowerAction(power_name, target, is_buff=True))
    assert target.current_intention is target.intentions[later]


@pytest.mark.parametrize("ascension,full", [(0, 3), (17, 4)])
@pytest.mark.parametrize("knocked_down", [False, True])
def test_byrd_refreshes_flying_at_enemy_start_only_if_still_airborne(ascension, full, knocked_down):
    player, combat = prepare()
    game_state.ascension = ascension
    bird = Byrd()
    combat.enemies[:] = [bird]
    bird.on_combat_start(game_state.current_floor)
    flying = bird.get_power("Flying")
    assert flying.amount == full
    if knocked_down:
        flying.amount = 1
    before = bird.hp
    play_from_empty_hand(Strike())
    assert before - bird.hp == 3
    if knocked_down:
        assert not bird.has_power("Flying")
        assert not bird._is_flying and bird.current_intention is bird.intentions["stunned"]
    else:
        assert stacks(bird, "Flying") == full - 1
        bird.current_intention = bird.intentions["caw"]
    end_round(combat, idle=False)
    assert stacks(bird, "Flying") == (0 if knocked_down else full)


@pytest.mark.parametrize("card_type", [Defend, Vault])
@pytest.mark.parametrize("allies", [0, 2])
@pytest.mark.parametrize("counter", [10, 11])
def test_time_warp_twelfth_play_grants_two_strength_to_each_living_enemy(card_type, allies, counter):
    player, combat = prepare("watcher")
    boss = TimeEater()
    combat.enemies[:] = [boss, *[Cultist() for _ in range(allies)]]
    boss.on_combat_start(game_state.current_floor)
    warp = boss.get_power("Time Warp")
    warp.card_counter = counter
    play_from_empty_hand(card_type())
    assert warp.card_counter == (11 if counter == 10 else 0)
    assert [stacks(enemy, "Strength") for enemy in combat.enemies] == [2 if counter == 11 else 0] * (allies + 1)
    assert combat.combat_state.current_phase == ("player_end" if counter == 11 or card_type is Vault else "player_action")
    if card_type is Defend:
        assert player.block == 5


@pytest.mark.parametrize("block", [0, 1, 3, 10])
@pytest.mark.parametrize("frost", [False, True])
def test_frost_resolves_before_blockable_constricted(block, frost, monkeypatch):
    player, combat = prepare("defect")
    source = SpireGrowth()
    combat.enemies[:] = [source]
    source.current_intention = source.intentions["Constrict"]
    assert combat.execute_enemy_phase() is None
    constricted = player.get_power("Constricted")
    assert constricted is not None
    constricted.amount = 3
    player.block = block
    if frost:
        player.orb_manager.orbs.append(FrostOrb())
    messages = observe_messages(monkeypatch)
    before = player.hp
    assert combat._end_player_phase() is None
    total = block + 2 * frost
    assert player.hp == before - max(0, 3 - total)
    assert player.block == max(0, total - 3)
    events = [message for message in messages if isinstance(message, (DamageResolvedMessage, BlockGainedMessage))]
    assert [type(message) for message in events] == [BlockGainedMessage] * frost + [DamageResolvedMessage]
    resolved = events[-1]
    assert isinstance(resolved, DamageResolvedMessage)
    assert resolved.source is source and resolved.damage_type == DamageType.THORNS


def test_like_water_remains_before_burn():
    player, combat = prepare("watcher")
    play_from_empty_hand(LikeWater())
    player.status_manager.status = StatusType.CALM
    player.card_manager.piles["hand"] = [Burn()]
    before = player.hp
    assert combat._end_player_phase() is None
    assert player.hp == before and player.block == 3


@pytest.mark.parametrize("outcome", ["death", "survives", "fairy"])
def test_burn_resolves_before_omega_and_true_death_stops_late_powers(outcome, monkeypatch):
    player, combat = prepare("watcher")
    enemy = combat.enemies[0]
    enemy.hp = 50
    play_from_empty_hand(Omega())
    if outcome == "fairy":
        player.potions.append(FairyInABottle())
    burn = Burn()
    burn.upgrade()
    player.card_manager.piles["hand"] = [burn]
    player.hp = 5 if outcome == "survives" else 1
    messages = observe_messages(monkeypatch)
    result = combat._end_player_phase()
    losses = [message.target for message in messages if isinstance(message, AnyHpLostMessage)]
    if outcome == "death":
        assert result is GameTerminalState.GAME_LOSE
        assert enemy.hp == 50 and losses == [player]
    else:
        assert not player.is_dead() and enemy.is_dead()
        assert losses == [player, enemy]


@pytest.mark.parametrize("ascension,block", [(0, 7), (7, 8), (17, 11)])
@pytest.mark.parametrize("legal_count", [0, 1, 2])
def test_shield_gremlin_filters_targets_at_resolution_and_draws_ai_once(ascension, block, legal_count):
    _, combat = prepare()
    game_state.ascension = ascension
    guard = ShieldGremlin()
    legal = [Cultist() for _ in range(legal_count)]
    gone, dying = Cultist(), Cultist()
    gone.is_escaping = True
    dying.is_dying = True
    combat.enemies[:] = [guard, gone, *legal, dying]
    guard.current_intention = guard.intentions["shield_gremlin_protect"]
    rng = cast(StreamRandom, get_rng("ai"))
    rng.seed(71)
    guard.execute_intention()
    assert rng.counter == 0
    assert game_state.drive_actions() is None
    expected = legal[StreamRandom(71).random_int(legal_count - 1)] if legal else guard
    assert [enemy.block for enemy in combat.enemies] == [
        block if enemy is expected else 0 for enemy in combat.enemies
    ]
    assert rng.counter == int(bool(legal))


@pytest.mark.parametrize("ascension,mad_bounds,torch_bounds", [
    (0, (20, 24), (38, 40)), (6, (20, 24), (38, 40)),
    (7, (21, 25), (38, 40)), (8, (21, 25), (38, 40)),
    (9, (21, 25), (40, 45)), (20, (21, 25), (40, 45)),
])
def test_enemy_construction_uses_original_hp_draw_bounds(ascension, mad_bounds, torch_bounds, monkeypatch):
    game_state.ascension = ascension
    rng = cast(StreamRandom, get_rng("monster_hp"))
    draw = rng.randint
    calls = []
    values = []

    def record(low, high):
        calls.append((low, high))
        value = draw(low, high)
        values.append(value)
        return value

    monkeypatch.setattr(rng, "randint", record)
    mad, torch = MadGremlin(), TorchHead()
    assert calls == [mad_bounds, (38, 40), torch_bounds]
    assert (mad.hp, torch.hp) == (values[0], values[2])
