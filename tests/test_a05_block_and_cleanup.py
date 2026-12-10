"""A05: card Block, damage kinds and combat-ending action order."""

import pytest

from actions.card import DrawCardsAction
from actions.combat import GainEnergyAction
from actions.combat_damage import DealDamageAction, GainBlockAction
from actions.combat_status import ApplyPowerAction
from cards.colorless.mind_blast import MindBlast
from cards.colorless.omega import Omega
from cards.colorless.panic_button import PanicButton
from cards.colorless.thinking_ahead import ThinkingAhead
from cards.defect.auto_shields import AutoShields
from cards.defect.compile_driver import CompileDriver
from cards.defect.reinforced_body import ReinforcedBody
from cards.defect.stack import Stack
from cards.ironclad.body_slam import BodySlam
from cards.ironclad.burning_pact import BurningPact
from cards.ironclad.defend import Defend
from cards.ironclad.entrench import Entrench
from cards.ironclad.flame_barrier import FlameBarrier
from cards.ironclad.havoc import Havoc
from cards.ironclad.pommel_strike import PommelStrike
from cards.ironclad.sentinel import Sentinel
from cards.ironclad.strike import Strike
from cards.ironclad.war_cry import WarCry
from cards.silent.blur import Blur
from cards.silent.burst import Burst
from cards.silent.choke import Choke
from cards.silent.escape_plan import EscapePlan
from cards.watcher.cut_through_fate import CutThroughFate
from cards.watcher.halt import Halt
from cards.watcher.judgment import Judgment
from cards.watcher.spirit_shield import SpiritShield
from enemies.act1.cultist import Cultist
from enemies.act3.dagger import Dagger
from enemies.act3.reptomancer import Reptomancer
from enemies.act4.corrupt_heart import CorruptHeart
from engine.game_state import game_state
from engine.messages import BlockGainedMessage, CardDrawnMessage, CreatureDiedMessage, ScryMessage
from orbs.frost import FrostOrb
from orbs.lightning import LightningOrb
from potions.global_potions import DuplicationPotion
from powers.definitions.dark_embrace import DarkEmbracePower
from powers.definitions.dexterity import DexterityPower
from powers.definitions.feel_no_pain import FeelNoPainPower
from powers.definitions.frail import FrailPower
from powers.definitions.intangible import IntangiblePower
from powers.definitions.poison import PoisonPower
from powers.definitions.strength import StrengthPower
from relics.character.ironclad import CharonsAshes
from relics.global_relics.shop import ChemicalX
from tests.test_a04_power_lifecycle import end_round, run, start_turn, use
from tests.test_combat_choice_protocols import play, prepare
from utils.result_types import GameTerminalState
from utils.types import DamageType, StatusType


def observe_messages(monkeypatch):
    messages = []
    publish = game_state.publish_message

    def record(message, **kwargs):
        messages.append(message)
        return publish(message, **kwargs)

    monkeypatch.setattr(game_state, "publish_message", record)
    return messages


def play_from_empty_hand(card, *, upgraded=False):
    if upgraded:
        card.upgrade()
    game_state.player.card_manager.piles["hand"] = [card]
    play(card)


def prepare_block(dexterity, frail):
    player = game_state.player
    if dexterity:
        player.add_power(DexterityPower(amount=dexterity))
    if frail:
        player.add_power(FrailPower(duration=3))


def block_awards(messages):
    return [message.amount for message in messages if isinstance(message, BlockGainedMessage)]


@pytest.mark.parametrize("initial", [995, 999])
def test_block_cap_keeps_positive_gain_events(initial, monkeypatch):
    player, combat = prepare()
    messages = observe_messages(monkeypatch)
    enemy = combat.enemies[0]
    before = enemy.hp
    from cards.ironclad.juggernaut import Juggernaut

    play_from_empty_hand(Juggernaut())
    player.block = initial
    run(GainBlockAction(block=10, target=player))
    assert player.block == 999
    assert block_awards(messages) == [10]
    assert enemy.hp == before - 5


@pytest.mark.parametrize("upgraded,base", [(False, 30), (True, 40)])
@pytest.mark.parametrize("dexterity,frail", [(0, False), (3, False), (0, True), (3, True)])
def test_panic_button_gives_one_modified_block_then_prevents_card_block_only(upgraded, base, dexterity, frail, monkeypatch):
    player, combat = prepare()
    messages = observe_messages(monkeypatch)
    start_turn(combat)
    prepare_block(dexterity, frail)
    expected = (base + dexterity) * (3 if frail else 4) // 4
    play_from_empty_hand(PanicButton(), upgraded=upgraded)
    assert player.block == expected and block_awards(messages) == [expected]
    play_from_empty_hand(Defend())
    assert player.block == expected and block_awards(messages) == [expected]
    run(GainBlockAction(block=5, target=player))
    assert player.block == expected + 5
    assert block_awards(messages) == [expected, 5]
    end_round(combat)
    start_turn(combat)
    assert player.has_power("No Block")
    play_from_empty_hand(Defend())
    assert player.block == 0 and block_awards(messages) == [expected, 5]
    end_round(combat)
    start_turn(combat)
    assert not player.has_power("No Block")


@pytest.mark.parametrize("card_type,base", [(Sentinel, 5), (FlameBarrier, 12)])
def test_base_block_cards_queue_only_one_modified_gain(card_type, base, monkeypatch):
    player, _ = prepare()
    messages = observe_messages(monkeypatch)
    prepare_block(2, False)
    play_from_empty_hand(card_type())
    assert player.block == base + 2 and block_awards(messages) == [base + 2]


def test_zero_card_direct_and_doubled_block_do_not_trigger_juggernaut(monkeypatch):
    from cards.ironclad.juggernaut import Juggernaut

    player, combat = prepare()
    messages = observe_messages(monkeypatch)
    enemy = combat.enemies[0]
    before = enemy.hp
    play_from_empty_hand(Juggernaut())
    prepare_block(-5, False)
    play_from_empty_hand(Defend())
    play_from_empty_hand(Entrench())
    run(GainBlockAction(block=0, target=player))
    assert player.block == 0 and enemy.hp == before
    assert block_awards(messages) == []
    run(GainBlockAction(block=5, target=player))
    assert enemy.hp == before - 5 and block_awards(messages) == [5]


@pytest.mark.parametrize("upgraded,base", [(False, 7), (True, 9)])
@pytest.mark.parametrize("energy,chemical", [(0, False), (0, True), (1, False), (3, False), (3, True)])
@pytest.mark.parametrize("dexterity,frail", [(3, False), (0, True)])
def test_reinforced_body_modifies_and_awards_every_x_hit(upgraded, base, energy, chemical, dexterity, frail, monkeypatch):
    from cards.ironclad.juggernaut import Juggernaut

    player, combat = prepare()
    enemy = combat.enemies[0]
    enemy.max_hp = enemy.hp = 200
    messages = observe_messages(monkeypatch)
    play_from_empty_hand(Juggernaut())
    player.energy = energy
    if chemical:
        player.relics.append(ChemicalX())
    prepare_block(dexterity, frail)
    play_from_empty_hand(ReinforcedBody(), upgraded=upgraded)
    per_hit = (base + dexterity) * (3 if frail else 4) // 4
    hits = energy + (2 if chemical else 0)
    assert block_awards(messages) == [per_hit] * hits
    assert player.block == per_hit * hits
    assert enemy.hp == 200 - 5 * hits and player.energy == 0


@pytest.mark.parametrize("duplicated,energy,chemical,expected_hits", [
    (False, 0, False, 0), (False, 3, True, 5),
    (True, 0, True, 4), (True, 3, True, 10),
])
def test_reinforced_body_keeps_the_resolved_x_for_autoplay_and_copies(duplicated, energy, chemical, expected_hits, monkeypatch):
    player, _ = prepare("defect")
    messages = observe_messages(monkeypatch)
    if chemical:
        player.relics.append(ChemicalX())
    prepare_block(2, False)
    player.energy = energy
    card = ReinforcedBody()
    if duplicated:
        use(DuplicationPotion(), player)
        play_from_empty_hand(card)
    else:
        player.card_manager.piles["draw_pile"] = [card]
        play_from_empty_hand(Havoc(), upgraded=True)
        assert card in player.card_manager.get_pile("exhaust_pile")
    assert block_awards(messages) == [9] * expected_hits


@pytest.mark.parametrize("upgraded,base,extra", [(False, 3, 9), (True, 4, 14)])
@pytest.mark.parametrize("wrath", [False, True])
def test_halt_modifies_each_component_then_dispatches_one_event(upgraded, base, extra, wrath, monkeypatch):
    player, _ = prepare("watcher")
    messages = observe_messages(monkeypatch)
    prepare_block(2, True)
    if wrath:
        player.status_manager.status = StatusType.WRATH
    play_from_empty_hand(Halt(), upgraded=upgraded)
    expected = (base + 2) * 3 // 4 + ((extra + 2) * 3 // 4 if wrath else 0)
    assert player.block == expected and block_awards(messages) == [expected]


@pytest.mark.parametrize("card_type,base", [(SpiritShield, 0), (Stack, 0), (AutoShields, 11), (EscapePlan, 3)])
def test_misc_card_block_producers_share_card_modifiers(card_type, base, monkeypatch):
    player, _ = prepare()
    messages = observe_messages(monkeypatch)
    player.card_manager.piles["draw_pile"] = [Defend()]
    prepare_block(2, False)
    play_from_empty_hand(card_type())
    assert block_awards(messages) == [base + 2]


def test_conditional_card_block_skips_when_conditions_fail(monkeypatch):
    player, _ = prepare()
    messages = observe_messages(monkeypatch)
    player.block = 1
    player.card_manager.piles["draw_pile"] = [Strike()]
    prepare_block(3, False)
    play_from_empty_hand(AutoShields())
    play_from_empty_hand(EscapePlan())
    assert player.block == 1 and block_awards(messages) == []


@pytest.mark.parametrize("copies", [1, 2, 3])
def test_each_blur_protects_one_player_turn_transition(copies):
    player, combat = prepare("silent")
    start_turn(combat)
    for _ in range(copies):
        play_from_empty_hand(Blur())
    for remaining in range(copies - 1, -1, -1):
        end_round(combat)
        start_turn(combat)
        assert player.block == copies * 5
        power = player.get_power("Blur")
        assert (0 if power is None else power.duration) == remaining
    end_round(combat)
    start_turn(combat)
    assert player.block == 0


@pytest.mark.parametrize("card_type,upgraded,expected", [
    (WarCry, False, 1), (WarCry, True, 2),
    (ThinkingAhead, False, 2), (ThinkingAhead, True, 2),
    (CompileDriver, False, 2), (CutThroughFate, False, 1),
])
def test_historical_duplicate_draw_producers_draw_only_once(card_type, upgraded, expected, monkeypatch):
    player, _ = prepare("defect")
    messages = observe_messages(monkeypatch)
    player.card_manager.piles["draw_pile"] = [Defend() for _ in range(8)]
    player.orb_manager.orbs[:] = [FrostOrb(), LightningOrb(), FrostOrb()]
    play_from_empty_hand(card_type(), upgraded=upgraded)
    assert sum(isinstance(message, CardDrawnMessage) for message in messages) == expected
    if card_type is CutThroughFate:
        scry = next(i for i, message in enumerate(messages) if isinstance(message, ScryMessage))
        draw = next(i for i, message in enumerate(messages) if isinstance(message, CardDrawnMessage))
        assert scry < draw


@pytest.mark.parametrize("upgraded,limit", [(False, 30), (True, 40)])
@pytest.mark.parametrize("relative_hp", [0, 1])
def test_judgment_kills_at_threshold_despite_exhausted_invincible(upgraded, limit, relative_hp, monkeypatch):
    _, combat = prepare("watcher")
    heart = CorruptHeart()
    combat.enemies[:] = [heart]
    heart.on_combat_start(game_state.current_floor)
    heart.hp = limit + relative_hp
    heart.block = 100
    invincible = heart.get_power("Invincible")
    invincible.remaining = 0
    heart.add_power(IntangiblePower(duration=2))
    messages = observe_messages(monkeypatch)
    play_from_empty_hand(Judgment(), upgraded=upgraded)
    deaths = [message for message in messages if isinstance(message, CreatureDiedMessage)]
    assert len(deaths) == (0 if relative_hp else 1)
    assert heart.hp == (limit + 1 if relative_hp else 0)
    assert heart.block == 100 and invincible.remaining == 0
    if not relative_hp:
        assert deaths[0].damage_type is DamageType.HP_LOSS
        assert combat._check_combat_end() is GameTerminalState.COMBAT_WIN


@pytest.mark.parametrize("card_type", [BodySlam, MindBlast])
@pytest.mark.parametrize("upgraded", [False, True])
def test_zero_base_dynamic_attacks_still_apply_strength(card_type, upgraded):
    player, combat = prepare()
    enemy = combat.enemies[0]
    before = enemy.hp
    player.add_power(StrengthPower(amount=3))
    play_from_empty_hand(card_type(), upgraded=upgraded)
    assert before - enemy.hp == 3


@pytest.mark.parametrize("upgraded_second", [False, True])
@pytest.mark.parametrize("intangible", [False, True])
def test_omega_stacks_then_hits_each_enemy_once(upgraded_second, intangible):
    player, combat = prepare("watcher")
    combat.enemies.append(Cultist())
    for enemy in combat.enemies:
        enemy.max_hp = enemy.hp = 500
        if intangible:
            enemy.add_power(IntangiblePower(duration=2))
    play_from_empty_hand(Omega())
    play_from_empty_hand(Omega(), upgraded=upgraded_second)
    amount = 110 if upgraded_second else 100
    assert [power.amount for power in player.powers if power.name == "Omega"] == [amount]
    assert combat._end_player_phase() is None
    assert [enemy.hp for enemy in combat.enemies] == [500 - (1 if intangible else amount)] * 2


@pytest.mark.parametrize("upgraded,loss", [(False, 3), (True, 5)])
@pytest.mark.parametrize("intangible", [False, True])
def test_choke_followup_loses_hp_without_using_block(upgraded, loss, intangible):
    _, combat = prepare("silent")
    enemy = combat.enemies[0]
    enemy.max_hp = enemy.hp = 100
    play_from_empty_hand(Choke(), upgraded=upgraded)
    before = enemy.hp
    enemy.block = 20
    if intangible:
        enemy.add_power(IntangiblePower(duration=1))
    play_from_empty_hand(Defend())
    assert enemy.block == 20
    assert before - enemy.hp == (1 if intangible else loss)


@pytest.mark.parametrize("sentinel", [False, True])
@pytest.mark.parametrize("last", [False, True])
def test_exhaust_after_havoc_finisher_preserves_non_draw_benefits(sentinel, last):
    player, combat = prepare()
    enemy = combat.enemies[0]
    enemy.hp = (5 if sentinel else 6) if last else 50
    player.add_power(DarkEmbracePower(amount=1))
    player.add_power(FeelNoPainPower(amount=3))
    if sentinel:
        from cards.ironclad.juggernaut import Juggernaut

        play_from_empty_hand(Juggernaut())
    player.energy = 8
    drawn = Defend()
    generated = Sentinel() if sentinel else Strike()
    player.card_manager.piles["draw_pile"] = [drawn, generated]
    play_from_empty_hand(Havoc())
    assert generated in player.card_manager.get_pile("exhaust_pile")
    assert enemy.is_dead() == last
    assert player.block == (8 if sentinel else 3)
    assert player.energy == (9 if sentinel else 7)
    assert (drawn in player.card_manager.get_pile("hand")) is (not last)


@pytest.mark.parametrize("damage_type", [DamageType.PHYSICAL, DamageType.THORNS])
@pytest.mark.parametrize("other_living", [False, True])
def test_dead_target_thorns_clears_only_at_the_finished_combat_boundary(damage_type, other_living, monkeypatch):
    player, combat = prepare()
    messages = observe_messages(monkeypatch)
    dead = combat.enemies[0]
    dead.hp = 1
    if other_living:
        combat.enemies.append(Cultist())
    run(DealDamageAction(1, target=dead, source=player))
    assert dead.is_dead()
    player.energy = 3
    player.card_manager.piles["draw_pile"] = [Defend()]
    game_state.add_actions([
        DealDamageAction(1, target=dead, damage_type=damage_type, source=player),
        DrawCardsAction(1),
        GainEnergyAction(energy=2),
        GainBlockAction(block=5, target=player),
    ])
    assert game_state.drive_actions() is None
    clears = damage_type is DamageType.THORNS and not other_living
    assert player.energy == (3 if clears else 5)
    assert len(player.card_manager.get_pile("hand")) == (0 if clears else 1)
    assert player.block == 5
    assert sum(isinstance(message, CreatureDiedMessage) for message in messages) == 1


@pytest.mark.parametrize("use_burst", [False, True])
@pytest.mark.parametrize("last", [False, True])
def test_charons_ashes_resolves_before_pact_draw_and_cancels_copy_only_on_clear(use_burst, last):
    player, combat = prepare()
    enemy = combat.enemies[0]
    enemy.hp = 3 if last else 50
    player.relics.append(CharonsAshes())
    if use_burst:
        play_from_empty_hand(Burst())
    else:
        use(DuplicationPotion(), player)
    pact = BurningPact()
    sentinel = Sentinel()
    player.card_manager.piles["hand"] = [pact, sentinel, Defend()]
    player.card_manager.piles["draw_pile"] = [Strike() for _ in range(8)]
    play(pact)
    assert sentinel in player.card_manager.get_pile("exhaust_pile")
    assert enemy.is_dead() == last
    played_draws = sum(isinstance(card, Strike) for card in player.card_manager.get_pile("hand"))
    assert played_draws == (0 if last else 4)
    assert game_state.active_card_plays == []


@pytest.mark.parametrize("poison", [False, True])
@pytest.mark.parametrize("count", [1, 2])
def test_reptomancer_death_defeats_daggers_before_pending_actions(poison, count, monkeypatch):
    player, combat = prepare()
    leader = Reptomancer()
    daggers = [Dagger() for _ in range(count)]
    combat.enemies[:] = [leader, *daggers]
    for enemy in combat.enemies:
        enemy.on_combat_start(game_state.current_floor)
    messages = observe_messages(monkeypatch)
    leader.hp = 1
    before = player.hp
    player.card_manager.piles["draw_pile"] = [Defend()]
    if poison:
        run(ApplyPowerAction(PoisonPower(amount=1), leader))
        end_round(combat, idle=False)
    else:
        play_from_empty_hand(PommelStrike())
    assert all(dagger.is_dead() for dagger in daggers)
    assert player.hp == before
    assert len(player.card_manager.get_pile("hand")) == 0
    assert len(player.card_manager.get_pile("draw_pile")) == 1
    assert [message.creature for message in messages if isinstance(message, CreatureDiedMessage)] == [leader, *daggers]
    assert combat._check_combat_end() is GameTerminalState.COMBAT_WIN
