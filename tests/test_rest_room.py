"""Test RestRoom basic functionality."""
import pytest

from actions.combat import HealAction
from engine.game_state import game_state
from relics.global_relics.common import RegalPillow
from rooms.rest import RestRoom


class TestRestRoomBasic:
    """Test RestRoom basic functionality without special relics."""

    def test_rest_room_creation(self):
        """Test RestRoom initialization."""
        rest_room = RestRoom()
        assert rest_room is not None
        assert rest_room.room_type.value == "Rest Site"
        assert rest_room.localization_prefix == "rooms"

    def test_rest_room_does_not_keep_action_queue(self):
        """Test RestRoom does not keep a room-local action queue."""
        rest_room = RestRoom()
        assert not hasattr(rest_room, "action_queue")

    def test_relic_check_without_relics(self):
        """Test _has_relic returns False when player has no relics."""
        from rooms.rest import _has_relic
        assert not _has_relic("AnyRelic")
        assert not _has_relic("")


@pytest.mark.parametrize("entry", ["_build_rest_menu", "_create_options"])
@pytest.mark.parametrize(
    ("max_hp", "hp", "with_pillow", "heal_amount", "hp_after"),
    [
        (76, 4, False, 22, 26),
        (76, 4, True, 37, 41),
        (76, 75, True, 37, 76),
        (80, 4, False, 24, 28),
    ],
)
def test_rest_heal(entry, max_hp, hp, with_pillow, heal_amount, hp_after):
    player = game_state.player
    player.max_hp = max_hp
    player.hp = hp
    if with_pillow:
        player.relics.append(RegalPillow())

    room = RestRoom()
    options = room._build_rest_menu().options if entry == "_build_rest_menu" else room._create_options()
    action = options[0].actions[0]
    assert isinstance(action, HealAction)
    assert action.amount == heal_amount
    action.execute()
    assert player.hp == hp_after


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
