from entities.creature import Creature
"""Comprehensive test for Reaper - AOE damage + lifesteal."""
import unittest

import pytest

from actions.combat_cards import AttackAction, PlayCardAction
from actions.combat_status import UsePotionAction
from cards.ironclad.reaper import Reaper
from cards.ironclad.strike import Strike
from enemies.act1.cultist import Cultist
from engine.messages import DamageDealtMessage, HealedMessage
from potions.global_potions import FirePotion
from powers.definitions import StrengthPower, VulnerablePower, WeakPower
from relics.character.ironclad import MagicFlower
from tests.test_combat_utils import CombatTestHelper
from utils.types import CardType, RarityType

class TestReaper(unittest.TestCase):
    def setUp(self):
        self.helper = CombatTestHelper()
    def tearDown(self):
        self.helper._reset_game_state()

    def test_basic_properties(self):
        card = Reaper()
        self.assertEqual(card.cost, 2)
        self.assertEqual(card.damage, 4)
        self.assertEqual(card.card_type, CardType.ATTACK)
        self.assertEqual(card.rarity, RarityType.RARE)

    def test_deals_damage_to_all_enemies(self):
        from enemies.act1.cultist import Cultist
        self.helper.create_player(max_hp=50)
        enemy1 = self.helper.create_enemy(Cultist, hp=100)
        enemy2 = self.helper.create_enemy(Cultist, hp=100)
        self.helper.start_combat([enemy1, enemy2])
        card = Reaper()
        self.helper.add_card_to_hand(card)
        # Reaper has ENEMY_ALL target type - don't pass specific target
        self.helper.play_card(card)
        # Should deal damage to all enemies (4 base)
        self.assertLess(enemy1.hp, 100)
        self.assertLess(enemy2.hp, 100)

    def test_heals_player_for_damage_dealt(self):
        from enemies.act1.cultist import Cultist
        self.helper.create_player(hp=50, max_hp=100)
        enemy = self.helper.create_enemy(Cultist, hp=100)
        self.helper.start_combat([enemy])
        card = Reaper()
        self.helper.add_card_to_hand(card)
        self.helper.play_card(card, target=enemy)
        # Player should be healed (started at 50 hp)
        self.assertGreater(self.helper.get_player_hp(), 50)

    def test_upgraded(self):
        card = Reaper()
        card.upgrade()
        self.assertEqual(card.damage, 5)

    def test_energy_cost(self):
        from enemies.act1.cultist import Cultist
        self.helper.create_player()
        enemy = self.helper.create_enemy(Cultist)
        self.helper.start_combat([enemy])
        card = Reaper()
        self.assertEqual(card.cost, 2)
        self.helper.add_card_to_hand(card)
        initial_energy = self.helper.game_state.player.energy
        self.helper.play_card(card)
        self.assertEqual(self.helper.game_state.player.energy, initial_energy - 2)


@pytest.mark.parametrize("pile", ["hand", "draw_pile", "discard_pile", "exhaust_pile"])
def test_unplayed_reaper_does_not_heal_other_damage(pile):
    helper = CombatTestHelper()
    player = helper.create_player(hp=50, max_hp=100)
    enemy = helper.create_enemy(Cultist, hp=100)
    helper.start_combat([enemy])
    player.card_manager.piles[pile].append(Reaper())
    strike = Strike()
    helper.add_card_to_hand(strike)
    potion = FirePotion()
    player.potions.append(potion)
    state = helper.game_state

    state.add_action(PlayCardAction(strike))
    state.drive_actions()
    assert enemy.hp == 94 and player.hp == 50

    state.add_action(UsePotionAction(potion, target=enemy))
    state.drive_actions()
    assert enemy.hp == 74 and player.hp == 50

    state.add_action(AttackAction(6, target=player, source=enemy))
    state.drive_actions()
    assert player.hp == 44


@pytest.mark.parametrize("health,block,upgraded,flower,expected_heal", [
    ((20, 20), (4, 5), False, False, 0),
    ((20, 1), (2, 0), False, False, 3),
    ((1, 1), (0, 0), False, False, 2),
    ((1, 1), (0, 0), False, True, 3),
    ((20, 20), (0, 0), True, True, 15),
])
def test_reaper_heals_once_for_actual_hp_loss(health, block, upgraded, flower, expected_heal, monkeypatch):
    helper = CombatTestHelper()
    player = helper.create_player(hp=50, max_hp=100)
    if flower:
        player.relics.append(MagicFlower())
    enemies = [helper.create_enemy(Cultist, hp=hp) for hp in health]
    helper.start_combat(enemies)
    for enemy, amount in zip(enemies, block, strict=True):
        enemy.block = amount
    state = helper.game_state
    messages = []
    publish = state.publish_message

    def observe(message, **kwargs):
        messages.append(message)
        return publish(message, **kwargs)

    monkeypatch.setattr(state, "publish_message", observe)
    card = Reaper()
    if upgraded:
        card.upgrade()
    helper.add_card_to_hand(card)
    helper.add_card_to_hand(Reaper())  # A second copy must not join this play's healing.
    state.add_action(PlayCardAction(card))
    state.drive_actions()

    unblocked = [max(0, card.damage - amount) for amount in block]
    assert [enemy.hp for enemy in enemies] == [max(0, hp - hit) for hp, hit in zip(health, unblocked, strict=True)]
    assert [m.amount for m in messages if isinstance(m, DamageDealtMessage)] == unblocked
    assert [m.amount for m in messages if isinstance(m, HealedMessage)] == ([expected_heal] if expected_heal else [])
    assert player.hp == 50 + expected_heal
    assert player.card_manager.piles["exhaust_pile"].count(card) == 1


def test_reaper_counts_damage_after_attack_modifiers_and_block():
    helper = CombatTestHelper()
    player = helper.create_player(hp=50, max_hp=100)
    enemy = helper.create_enemy(Cultist, hp=100)
    helper.start_combat([enemy])
    player.add_power(StrengthPower(amount=2))
    player.add_power(WeakPower(duration=1))
    enemy.add_power(VulnerablePower(duration=1))
    enemy.block = 1
    card = Reaper()
    helper.add_card_to_hand(card)
    helper.game_state.add_action(PlayCardAction(card))
    helper.game_state.drive_actions()
    assert (enemy.hp, enemy.block, player.hp) == (95, 0, 55)
