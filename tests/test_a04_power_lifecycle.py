"""A04 regressions for status application, stacking and turn timing."""

import pytest

from actions.combat_status import ApplyPowerAction, RemovePowerAction, UsePotionAction
from cards.colorless.dark_shackles import DarkShackles
from cards.colorless.sadistic_nature import SadisticNature
from cards.defect.defragment import Defragment
from cards.ironclad.berserk import Berserk
from cards.ironclad.defend import Defend
from cards.ironclad.strike import Strike
from cards.ironclad.uppercut import Uppercut
from cards.silent.bullet_time import BulletTime
from cards.silent.piercing_wail import PiercingWail
from cards.watcher.fasting import Fasting
from enemies.act1.acid_slime import AcidSlimeM, AcidSlimeS
from enemies.act1.cultist import Cultist
from enemies.act1.fungi_beast import FungiBeast
from enemies.act1.louse import GreenLouse
from enemies.act1.slaver import BlueSlaver, RedSlaver
from enemies.act1.spike_slime import SpikeSlimeM
from enemies.act1.the_guardian import TheGuardian
from enemies.act2.chosen import Chosen
from enemies.act2.mystic import Mystic
from enemies.act2.shelled_parasite import ShelledParasite
from enemies.act2.snake_plant import SnakePlant
from enemies.act2.spheric_guardian import SphericGuardian
from enemies.act2.the_champ import TheChamp
from enemies.act2.the_collector import TheCollector
from enemies.act3.giant_head import GiantHead
from enemies.act3.nemesis import Nemesis
from enemies.act3.time_eater import TimeEater
from enemies.act3.transient import Transient
from engine.game_state import game_state
from potions.global_potions import AncientPotion, RegenPotion, WeakPotion
from potions.silent import GhostInAJar, PoisonPotion
from powers.definitions.artifact import ArtifactPower
from powers.definitions.dexterity import DexterityPower
from powers.definitions.draw_reduction import DrawReductionPower
from powers.definitions.focus import FocusPower
from powers.definitions.intangible import IntangiblePower
from powers.definitions.poison import PoisonPower
from powers.definitions.strength import StrengthPower
from relics.character.ironclad import ChampionBelt, OrangePellets
from relics.character.silent import TheSpecimen
from relics.character.watcher import Duality
from relics.global_relics.boss import SacredBark
from relics.global_relics.common import BagOfMarbles
from relics.global_relics.event import GremlinVisage, RedMask
from tests.test_combat_choice_protocols import play, prepare


def run(action):
    game_state.add_action(action)
    assert game_state.drive_actions() is None


def use(potion, target):
    game_state.player.potions.append(potion)
    run(UsePotionAction(potion, target))
    assert potion not in game_state.player.potions


def stacks(target, power):
    instance = target.get_power(power)
    return 0 if instance is None else instance.amount


def end_round(combat, *, idle=True):
    assert combat._end_player_phase() is None
    if idle:
        for enemy in combat.enemies:
            enemy.current_intention = None
    assert combat.execute_enemy_phase() is None


def start_turn(combat):
    combat._start_player_turn()
    assert game_state.drive_actions() is None


@pytest.mark.parametrize("bark", [False, True])
def test_regen_potion_heals_and_loses_one_stack_per_player_turn(bark):
    player, combat = prepare()
    if bark:
        player.relics.append(SacredBark())
    player.max_hp, player.hp = 100, 50
    use(RegenPotion(), player)
    amount = 10 if bark else 5
    assert stacks(player, "Regeneration") == amount
    for turn in range(1, amount + 1):
        end_round(combat)
        assert player.hp == min(100, 50 + sum(range(amount - turn + 1, amount + 1)))
        assert stacks(player, "Regeneration") == amount - turn
        start_turn(combat)
    assert player.get_power("Regeneration") is None


@pytest.mark.parametrize("existing,first,second", [(0, 2, 1), (1, 2, 1)])
def test_louse_new_weak_skips_first_decay_but_stacking_does_not_refresh_it(existing, first, second):
    player, combat = prepare()
    enemy = GreenLouse()
    combat.enemies[:] = [enemy]
    if existing:
        run(ApplyPowerAction("Weak", player, amount=existing))
    enemy.current_intention = enemy.intentions["spit_web"]
    end_round(combat, idle=False)
    assert stacks(player, "Weak") == first
    start_turn(combat)
    end_round(combat)
    assert stacks(player, "Weak") == second


@pytest.mark.parametrize("enemy_type,intent,expected", [
    (Chosen, "drain", {"Weak": 3}),
    (Chosen, "debilitate", {"Vulnerable": 2}),
    (BlueSlaver, "rake", {"Weak": 1}),
    (RedSlaver, "scrape", {"Vulnerable": 1}),
    (SpikeSlimeM, "lick", {"Frail": 1}),
    (AcidSlimeM, "lick", {"Weak": 1}),
    (AcidSlimeS, "lick", {"Weak": 1}),
    (TheGuardian, "vent_steam", {"Weak": 2, "Vulnerable": 2}),
    (Mystic, "attack", {"Frail": 2}),
    (ShelledParasite, "felt", {"Frail": 2}),
    (SnakePlant, "enfeebling_spores", {"Weak": 2, "Frail": 2}),
    (SphericGuardian, "debuff_attack", {"Frail": 5}),
    (TheChamp, "Face Slap", {"Vulnerable": 2, "Frail": 2}),
    (TheCollector, "Mega Debuff", {"Vulnerable": 3, "Weak": 3, "Frail": 3}),
    (GiantHead, "Glare", {"Weak": 1}),
    (TimeEater, "Ripple", {"Vulnerable": 1, "Weak": 1}),
])
def test_enemy_debuff_keeps_its_initial_count_through_the_first_round(enemy_type, intent, expected):
    player, combat = prepare()
    enemy = enemy_type()
    combat.enemies[:] = [enemy]
    enemy.current_intention = enemy.intentions[intent]
    end_round(combat, idle=False)
    assert {name: stacks(player, name) for name in expected} == expected
    start_turn(combat)
    if isinstance(enemy, GiantHead):
        enemy.current_intention = enemy.intentions["Count"]
        end_round(combat, idle=False)
    else:
        end_round(combat)
    assert {name: stacks(player, name) for name in expected} == {
        name: value - 1 for name, value in expected.items()
    }


def test_fungi_beast_player_turn_death_does_not_skip_vulnerable_decay():
    player, combat = prepare()
    enemy = FungiBeast()
    enemy.hp = 1
    combat.enemies.insert(0, enemy)
    strike = Strike()
    player.card_manager.piles["hand"] = [strike]
    play(strike)
    assert enemy.is_dead()
    assert stacks(player, "Vulnerable") == 2
    end_round(combat)
    assert stacks(player, "Vulnerable") == 1
    start_turn(combat)
    end_round(combat)
    assert player.get_power("Vulnerable") is None


@pytest.mark.parametrize("gain_artifact_between", [False, True])
def test_repeated_no_draw_expires_and_does_not_consume_artifact(gain_artifact_between):
    player, combat = prepare("silent")
    cards = [BulletTime(), BulletTime()]
    player.card_manager.piles["hand"] = cards.copy()
    play(cards[0])
    if gain_artifact_between:
        use(AncientPotion(), player)
    play(cards[1])
    status = player.get_power("No Draw")
    assert status is not None and status.duration == 1
    assert stacks(player, "Artifact") == int(gain_artifact_between)
    end_round(combat)
    assert player.get_power("No Draw") is None


def test_initial_no_draw_can_be_blocked_by_artifact():
    player, _ = prepare("silent")
    use(AncientPotion(), player)
    card = BulletTime()
    player.card_manager.piles["hand"] = [card]
    play(card)
    assert player.get_power("No Draw") is None
    assert player.get_power("Artifact") is None


@pytest.mark.parametrize("turns", [1, 2, 4])
def test_prepared_draw_reduction_loses_one_card_per_round(turns):
    player, combat = prepare()
    start_turn(combat)
    player.base_draw_count = 5
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(30)]
    assert combat._end_player_phase() is None
    run(ApplyPowerAction(DrawReductionPower(amount=turns), player))
    combat.enemies[0].current_intention = None
    assert combat.execute_enemy_phase() is None
    for remaining in range(turns, -1, -1):
        start_turn(combat)
        assert len(player.card_manager.get_pile("hand")) == (4 if remaining else 5)
        assert stacks(player, "Draw Reduction") == remaining
        end_round(combat)


def test_time_eater_head_slam_reduces_the_next_draw_then_expires():
    player, combat = prepare()
    start_turn(combat)
    player.base_draw_count = 5
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(12)]
    enemy = TimeEater()
    combat.enemies[:] = [enemy]
    enemy.current_intention = enemy.intentions["Head Slam"]
    end_round(combat, idle=False)
    start_turn(combat)
    assert len(player.card_manager.get_pile("hand")) == 4
    assert combat._end_player_phase() is None
    assert stacks(player, "Draw Reduction") == 1
    enemy.current_intention = None
    assert combat.execute_enemy_phase() is None
    assert player.get_power("Draw Reduction") is None
    start_turn(combat)
    assert len(player.card_manager.get_pile("hand")) == 5


@pytest.mark.parametrize("turns", [1, 2, 3])
def test_monster_and_player_intangible_expire_in_their_own_phases(turns):
    player, combat = prepare()
    enemy = combat.enemies[0]
    enemy.add_power(IntangiblePower(duration=turns))
    player.add_power(IntangiblePower(duration=turns))
    end_round(combat)
    assert stacks(enemy, "Intangible") == turns
    assert stacks(player, "Intangible") == turns - 1
    for remaining in range(turns - 1, -1, -1):
        start_turn(combat)
        end_round(combat)
        assert stacks(enemy, "Intangible") == remaining
    assert enemy.get_power("Intangible") is None


def test_nemesis_alternates_intangible_through_real_enemy_phases():
    _, combat = prepare()
    enemy = Nemesis()
    combat.enemies[:] = [enemy]
    enemy.current_intention = enemy.intentions["Tri Burn"]
    for expected in (1, 0, 1):
        end_round(combat, idle=False)
        assert stacks(enemy, "Intangible") == expected
        start_turn(combat)


@pytest.mark.parametrize("bark,amount", [(False, 1), (True, 2)])
def test_ghost_in_a_jar_uses_full_potency(bark, amount):
    player, combat = prepare("silent")
    if bark:
        player.relics.append(SacredBark())
    use(GhostInAJar(), player)
    assert stacks(player, "Intangible") == amount
    end_round(combat)
    assert stacks(player, "Intangible") == amount - 1


@pytest.mark.parametrize("bark,amount", [(False, 6), (True, 12)])
def test_poison_potion_uses_full_potency(bark, amount):
    player, combat = prepare("silent")
    if bark:
        player.relics.append(SacredBark())
    enemy = combat.enemies[0]
    before = enemy.hp
    use(PoisonPotion(), enemy)
    assert stacks(enemy, "Poison") == amount
    end_round(combat)
    assert (before - enemy.hp, stacks(enemy, "Poison")) == (amount, amount - 1)


def test_specimen_transfers_poison_with_its_original_count():
    player, combat = prepare("silent")
    player.relics.append(TheSpecimen())
    enemy = Cultist()
    combat.enemies.insert(0, enemy)
    enemy.hp = 1
    enemy.add_power(PoisonPower(amount=5))
    card = Strike()
    player.card_manager.piles["hand"] = [card]
    play(card)
    assert enemy.is_dead() and stacks(combat.enemies[-1], "Poison") == 5


@pytest.mark.parametrize("power_type", [StrengthPower, DexterityPower, FocusPower])
def test_attribute_applies_signed_classification_before_stacking(power_type):
    player, _ = prepare()
    power = power_type(amount=2)
    player.add_power(power)
    player.add_power(ArtifactPower(amount=1))
    run(ApplyPowerAction(power_type(amount=-3), player))
    assert power.amount == 2 and power.is_buff and stacks(player, "Artifact") == 0
    run(ApplyPowerAction(power_type(amount=-3), player))
    assert power.amount == -1 and not power.is_buff
    run(ApplyPowerAction(power_type(amount=2), player))
    assert power.amount == 1 and power.is_buff
    run(ApplyPowerAction(power_type(amount=-1), player))
    assert power not in player.powers


@pytest.mark.parametrize("power_type", [StrengthPower, DexterityPower, FocusPower])
@pytest.mark.parametrize("sign", [-1, 1])
def test_attribute_stack_bounds_both_directions(power_type, sign):
    player, _ = prepare()
    initial = power_type(amount=995 * sign)
    player.add_power(initial)
    run(ApplyPowerAction(power_type(amount=10 * sign), player))
    assert initial.amount == 999 * sign
    assert initial.is_buff == (sign > 0)


@pytest.mark.parametrize("initial", [-2, -1, 0, 2])
def test_duality_restores_signed_dexterity_after_attack(initial):
    player, combat = prepare("watcher")
    player.relics.append(Duality())
    if initial:
        player.add_power(DexterityPower(amount=initial))
    card = Strike()
    player.card_manager.piles["hand"] = [card]
    play(card)
    assert stacks(player, "Dexterity") == initial + 1
    end_round(combat)
    assert stacks(player, "Dexterity") == initial
    assert (player.get_power("Dexterity") is None) == (initial == 0)


def test_pellets_cleans_current_debuffs_and_keeps_focus_that_turned_positive():
    player, _ = prepare("defect")
    player.relics.append(OrangePellets())
    player.add_power(FocusPower(amount=-1))
    player.add_power(StrengthPower(amount=-1))
    focus = Defragment()
    focus.upgrade()
    cards = [Strike(), Defend(), focus]
    player.card_manager.piles["hand"] = cards.copy()
    for card in cards:
        play(card)
    assert stacks(player, "Focus") == 1
    assert player.get_power("Strength") is None


def test_filtered_removal_checks_actual_power_matched_by_id():
    player, _ = prepare()
    run(ApplyPowerAction("Weak", player, amount=2))
    run(RemovePowerAction("WeakPower", player, is_buff=True))
    assert stacks(player, "Weak") == 2
    run(RemovePowerAction("WeakPower", player, is_buff=False))
    assert player.get_power("Weak") is None


@pytest.mark.parametrize("upgraded,damage", [(False, 5), (True, 7)])
def test_sadistic_nature_reacts_to_successful_debuff_reapplication(upgraded, damage):
    player, combat = prepare()
    enemy = combat.enemies[0]
    nature = SadisticNature()
    if upgraded:
        nature.upgrade()
    player.card_manager.piles["hand"] = [nature]
    play(nature)
    enemy.add_power(ArtifactPower(amount=1))
    before = enemy.hp
    use(WeakPotion(), enemy)
    assert enemy.hp == before and enemy.get_power("Weak") is None
    for count in (1, 2):
        use(WeakPotion(), enemy)
        assert stacks(enemy, "Weak") == count * 3
        assert enemy.hp == before - count * damage
    before = enemy.hp
    run(ApplyPowerAction("Weak", enemy, amount=1, source=enemy))
    assert stacks(enemy, "Weak") == 7 and enemy.hp == before


def test_transient_weakening_itself_does_not_trigger_sadistic_nature():
    player, combat = prepare()
    enemy = Transient()
    combat.enemies[:] = [enemy]
    enemy.on_combat_start(game_state.current_floor)
    cards = [SadisticNature(), Strike()]
    player.card_manager.piles["hand"] = cards.copy()
    before = enemy.hp
    for card in cards:
        play(card)
    assert before - enemy.hp == 6
    assert stacks(enemy, "Strength") == -6
    assert stacks(enemy, "Strength Up") == 6


@pytest.mark.parametrize("upgraded,amount", [(False, 1), (True, 2)])
@pytest.mark.parametrize("artifact", [0, 1, 2])
def test_uppercut_applies_weak_before_vulnerable(upgraded, amount, artifact):
    player, combat = prepare()
    enemy = combat.enemies[0]
    if artifact:
        enemy.add_power(ArtifactPower(amount=artifact))
    card = Uppercut()
    if upgraded:
        card.upgrade()
    player.card_manager.piles["hand"] = [card]
    play(card)
    assert stacks(enemy, "Artifact") == 0
    assert stacks(enemy, "Weak") == (0 if artifact else amount)
    assert stacks(enemy, "Vulnerable") == (0 if artifact == 2 else amount)


@pytest.mark.parametrize("upgraded,amount", [(False, 3), (True, 4)])
def test_fasting_penalty_is_blocked_once_then_applies(upgraded, amount):
    player, combat = prepare("watcher")
    start_turn(combat)
    player.add_power(ArtifactPower(amount=1))
    cards = [Fasting(), Fasting()]
    if upgraded:
        for card in cards:
            card.upgrade()
    player.card_manager.piles["hand"] = cards.copy()
    play(cards[0])
    assert player.get_power("Artifact") is None and player.get_power("Fasting") is None
    assert stacks(player, "Strength") == stacks(player, "Dexterity") == amount
    play(cards[1])
    assert player.has_power("Fasting")
    end_round(combat)
    start_turn(combat)
    assert player.energy == player.max_energy - 1


@pytest.mark.parametrize("upgraded", [False, True])
def test_berserk_keeps_the_energy_buff_and_artifact_blocks_vulnerable(upgraded):
    player, combat = prepare()
    start_turn(combat)
    player.add_power(ArtifactPower(amount=1))
    card = Berserk()
    if upgraded:
        card.upgrade()
    player.card_manager.piles["hand"] = [card]
    play(card)
    assert stacks(player, "Berserk") == 1
    assert player.get_power("Artifact") is None and player.get_power("Vulnerable") is None
    end_round(combat)
    start_turn(combat)
    assert player.energy == player.max_energy + 1


@pytest.mark.parametrize("card_type,upgraded,amount", [
    (DarkShackles, False, 9), (DarkShackles, True, 15),
    (PiercingWail, False, 6), (PiercingWail, True, 8),
])
@pytest.mark.parametrize("artifact,initial", [(False, 0), (False, 4), (True, 4)])
def test_temporary_strength_loss_only_restores_successful_loss(card_type, upgraded, amount, artifact, initial):
    player, combat = prepare()
    enemy = combat.enemies[0]
    if initial:
        enemy.add_power(StrengthPower(amount=initial))
    if artifact:
        enemy.add_power(ArtifactPower(amount=1))
    card = card_type()
    if upgraded:
        card.upgrade()
    player.card_manager.piles["hand"] = [card]
    play(card)
    assert stacks(enemy, "Strength") == (initial if artifact else initial - amount)
    assert stacks(enemy, "Strength Up") == (0 if artifact else amount)
    assert enemy.get_power("Artifact") is None
    end_round(combat)
    assert stacks(enemy, "Strength") == initial
    assert enemy.get_power("Strength Up") is None
    assert (enemy.get_power("Strength") is None) == (initial == 0)


def test_gremlin_visage_weakens_the_player_at_combat_start():
    player, combat = prepare()
    player.relics.append(GremlinVisage())
    combat._init_combat()
    assert game_state.drive_actions() is None
    assert stacks(player, "Weak") == 1
    assert combat.enemies[0].get_power("Weak") is None
    end_round(combat)
    assert player.get_power("Weak") is None


def test_bag_of_marbles_red_mask_and_champion_belt_apply_one_stack_each():
    player, combat = prepare()
    player.relics.extend([BagOfMarbles(), RedMask(), ChampionBelt()])
    combat._init_combat()
    assert game_state.drive_actions() is None
    enemy = combat.enemies[0]
    assert stacks(enemy, "Vulnerable") == 1
    assert stacks(enemy, "Weak") == 2
    card = Uppercut()
    player.card_manager.piles["hand"] = [card]
    play(card)
    assert stacks(enemy, "Vulnerable") == 2
    assert stacks(enemy, "Weak") == 4
