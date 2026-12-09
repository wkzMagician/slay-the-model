"""Tests for room system."""

import unittest
from unittest.mock import Mock

from enemies.act2.book_of_stabbing import BookOfStabbing
from relics.global_relics.common import PreservedInsect
from rooms.combat import CombatRoom
from rooms.rest import RestRoom
from rooms.shop import ShopRoom
from rooms.treasure import TreasureRoom
from rooms.event import EventRoom
from engine.game_state import game_state
from utils.types import RoomType


class TestRooms(unittest.TestCase):
    """Test room functionality."""

    def setUp(self):
        game_state._initialized = False
        game_state.__init__()
        game_state.player = Mock()

    def test_create_combat_room(self):
        """Test CombatRoom can be created."""
        room = CombatRoom(enemies=[], room_type="MONSTER", encounter_name="test")
        self.assertIsInstance(room, CombatRoom)

    def test_preserved_insect_caps_current_hp_only_in_elite_rooms(self):
        game_state.player.relics = [PreservedInsect()]
        for room_type, expected_hp in ((RoomType.ELITE, 128), (RoomType.MONSTER, 171)):
            with self.subTest(room_type=room_type):
                healthy = BookOfStabbing()
                healthy.max_hp = healthy.hp = 171
                injured = BookOfStabbing()
                injured.max_hp = 171
                injured.hp = 90

                room = CombatRoom(enemies=[healthy, injured], room_type=room_type)
                room.init()

                self.assertEqual((healthy.hp, healthy.max_hp), (expected_hp, 171))
                self.assertEqual((injured.hp, injured.max_hp), (90, 171))

    def test_create_rest_room(self):
        """Test RestRoom can be created."""
        room = RestRoom()
        self.assertIsInstance(room, RestRoom)

    def test_create_shop_room(self):
        """Test ShopRoom can be created."""
        room = ShopRoom()
        self.assertIsInstance(room, ShopRoom)

    def test_create_treasure_room(self):
        """Test TreasureRoom can be created."""
        room = TreasureRoom()
        self.assertIsInstance(room, TreasureRoom)

    def test_create_event_room(self):
        """Test EventRoom can be created."""
        room = EventRoom()
        self.assertIsInstance(room, EventRoom)

    def test_create_boss_room(self):
        """Test boss room can be created."""
        room = CombatRoom(enemies=[], room_type="BOSS", encounter_name="test_boss")
        self.assertIsInstance(room, CombatRoom)


if __name__ == "__main__":
    unittest.main()
