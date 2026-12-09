"""Test Act 3 monsters"""
import unittest
import localization
from engine.game_state import game_state
from enemies.act3.awakened_one import AwakenedOne
from enemies.act3.dagger import Dagger
from enemies.act3.darkling import Darkling
from enemies.act3.exploder import Exploder
from enemies.act3.giant_head import GiantHead
from enemies.act3.giant_head_intentions import CountIntention, GlareIntention
from enemies.act3.nemesis import Nemesis
from enemies.act3.orb_walker import OrbWalker
from enemies.act3.reptomancer import Reptomancer
from enemies.act3.repulsor import Repulsor
from enemies.act3.spiker import Spiker
from enemies.act3.spire_growth import SpireGrowth
from enemies.act3.time_eater import TimeEater
from enemies.act3.transient import Transient
from enemies.act3.writhing_mass import WrithingMass
from player.player import Player
from powers.definitions.slow import SlowPower
from utils.types import EnemyType

class TestAct3Monsters(unittest.TestCase):
    def setUp(self):
        self._original_language = localization.current_language

    def tearDown(self):
        localization.set_language(self._original_language)

    def test_awakened_one_is_boss(self):
        m = AwakenedOne()
        self.assertEqual(m.enemy_type, EnemyType.BOSS)

    def test_dagger_hp(self):
        m = Dagger()
        self.assertIn(m.hp, range(20, 26))

    def test_darkling_hp(self):
        game_state.ascension = 0
        m = Darkling()
        self.assertIn(m.hp, range(48, 57))

    def test_exploder_hp(self):
        m = Exploder()
        self.assertGreaterEqual(m.hp, 20)

    def test_giant_head_is_elite(self):
        m = GiantHead()
        self.assertEqual(m.enemy_type, EnemyType.ELITE)

    def test_giant_head_localized_text(self):
        game_state.player = Player()
        enemy = GiantHead()

        self.assertEqual(
            SlowPower(owner=enemy).local("description").resolve(),
            "Whenever you play a card, this enemy receives 10% more damage from Attacks this turn.",
        )
        self.assertEqual(GlareIntention(enemy).description.resolve(), "Apply 1 Weak.")
        self.assertEqual(CountIntention(enemy).description.resolve(), "Deal 13 damage.")

    def test_giant_head_localized_text_in_chinese(self):
        localization.set_language("zh")
        game_state.player = Player()
        enemy = GiantHead()

        self.assertEqual(
            SlowPower(owner=enemy).local("description").resolve(),
            "每当你打出一张牌，本回合该敌人受到的攻击伤害增加 10%。",
        )
        self.assertEqual(GlareIntention(enemy).description.resolve(), "施加 1 层虚弱。")
        self.assertEqual(CountIntention(enemy).description.resolve(), "造成 13 点伤害。")

    def test_nemesis_is_elite(self):
        m = Nemesis()
        self.assertEqual(m.enemy_type, EnemyType.ELITE)

    def test_orb_walker_hp(self):
        m = OrbWalker()
        self.assertGreaterEqual(m.hp, 50)

    def test_reptomancer_hp(self):
        m = Reptomancer()
        self.assertGreaterEqual(m.hp, 100)

    def test_repulsor_hp(self):
        m = Repulsor()
        self.assertGreaterEqual(m.hp, 29)

    def test_spiker_hp(self):
        m = Spiker()
        self.assertGreaterEqual(m.hp, 40)

    def test_spire_growth_hp(self):
        m = SpireGrowth()
        self.assertGreaterEqual(m.hp, 100)

    def test_time_eater_is_boss(self):
        m = TimeEater()
        self.assertEqual(m.enemy_type, EnemyType.BOSS)

    def test_transient_hp(self):
        m = Transient()
        self.assertGreaterEqual(m.hp, 50)

    def test_writhing_mass_hp(self):
        m = WrithingMass()
        self.assertGreaterEqual(m.hp, 100)

if __name__ == '__main__':
    unittest.main()
