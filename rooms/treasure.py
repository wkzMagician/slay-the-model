"""
Treasure room implementation.
"""
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from tui.print_utils import tui_print
from actions.display import InputRequestAction, DisplayTextAction
from actions.misc import LeaveRoomAction, OpenChestAction
from engine.game_state import game_state
from localization import LocalStr, t
from rooms.base import Room
from utils.option import Option
from utils.registry import register
from utils.types import RarityType, RoomType


# Base gold, gold cutoff, common cutoff, cumulative uncommon cutoff.
CHEST_REWARD_THRESHOLDS = {
    "small": (25, 50, 75, 100),
    "medium": (50, 35, 35, 85),
    "large": (75, 50, 0, 75),
}


@register("room")
class TreasureRoom(Room):
    """Treasure room where player can open chests"""

    def __init__(self, is_boss=False, **kwargs):
        super().__init__(**kwargs)
        self.room_type = RoomType.TREASURE
        self.localization_prefix = "rooms"
        self.is_boss = is_boss
        self.chest_type = None
        self.chest_opened = False
        self.chest_reward: tuple[int, RarityType] | None = None
        self._boss_relic_choices = None
        self.boss_choice_resolved = False

    def init(self):
        """Generate the chest and its base reward together on room entry."""
        if self.chest_opened:
            return
        if self.chest_type is None:
            self._determine_chest_type()
        # Prepared rooms and older room states can have a size without a reward.
        if self.chest_type == "boss":
            self.boss_relic_choices()
            return
        if getattr(self, "chest_reward", None) is not None:
            return
        if self.chest_type not in CHEST_REWARD_THRESHOLDS:
            raise ValueError(f"Invalid chest type: {self.chest_type}")
        base_gold, gold_cutoff, common_cutoff, uncommon_cutoff = CHEST_REWARD_THRESHOLDS[self.chest_type]
        roll = get_rng("treasure").randint(0, 99)
        if roll < common_cutoff:
            rarity = RarityType.COMMON
        elif roll < uncommon_cutoff:
            rarity = RarityType.UNCOMMON
        else:
            rarity = RarityType.RARE
        self.chest_reward = (base_gold if roll < gold_cutoff else 0, rarity)

    def _determine_chest_type(self):
        """Determine type of chest based on random roll. Returns a chest type string."""
        if self.is_boss:
            self.chest_type = "boss"
        else:
            roll = get_rng("treasure").randint(0, 99)
            self.chest_type = "small" if roll < 50 else "medium" if roll < 83 else "large"
        return self.chest_type

    def _get_small_chest_contents(self):
        """Get contents for a small chest."""
        from utils.types import RarityType
        from relics.relics import get_random_relic_by_rarity
        # Small chest: 23-27 gold + 1 common relic
        gold = get_rng("treasure").randint(23, 27)
        relic_classes = get_random_relic_by_rarity(RarityType.COMMON)
        relic = relic_classes[0]() if relic_classes else None
        return {"gold": gold, "relic": RarityType.COMMON, "relics": [relic] if relic else []}

    def _get_medium_chest_contents(self):
        """Get contents for a medium chest."""
        from utils.types import RarityType
        from relics.relics import get_random_relic_by_rarity
        # Medium chest: 45-55 gold + 1 uncommon relic
        gold = get_rng("treasure").randint(45, 55)
        relic_classes = get_random_relic_by_rarity(RarityType.UNCOMMON)
        relic = relic_classes[0]() if relic_classes else None
        return {"gold": gold, "relic": RarityType.UNCOMMON, "relics": [relic] if relic else []}

    def _get_large_chest_contents(self):
        """Get contents for a large chest."""
        from utils.types import RarityType
        from relics.relics import get_random_relic_by_rarity
        # Large chest: 68-82 gold + 1 rare relic
        gold = get_rng("treasure").randint(68, 82)
        relic_classes = get_random_relic_by_rarity(RarityType.RARE)
        relic = relic_classes[0]() if relic_classes else None
        return {"gold": gold, "relic": RarityType.RARE, "relics": [relic] if relic else []}

    def boss_relic_choices(self):
        from relics.boss_pool import draw_boss_relic_choices

        if self._boss_relic_choices is None:
            self._boss_relic_choices = draw_boss_relic_choices()
        return self._boss_relic_choices

    def _get_boss_chest_contents(self):
        from utils.types import RarityType

        return {"gold": 0, "relic": RarityType.BOSS, "relics": self.boss_relic_choices()}

    def get_chest_open_actions(self):
        """Collect relic actions triggered when this chest is opened."""
        if not game_state or not game_state.player:
            return []

        actions = []
        for relic in list(game_state.player.relics):
            hook = getattr(relic, "on_chest_open", None)
            if not hook:
                continue
            result = hook(chest_type=self.chest_type)
            if not result:
                continue
            if isinstance(result, list):
                actions.extend(result)
            else:
                actions.append(result)
        return actions

    def enter(self) -> None:
        """Enter treasure room and return the initial treasure actions."""
        add_actions([
            DisplayTextAction(text_key="rooms.TreasureRoom.enter"),
            self._build_treasure_menu(),
        ])

    def leave(self):
        super().leave()
        if (self.is_boss and game_state.current_room is self and game_state.floor_in_act == 17
                and game_state.current_act in (1, 2)):
            game_state.current_act += 1
            game_state.floor_in_act = 0

    def _build_treasure_menu(self):
        """Build treasure room menu and return InputRequestAction"""
        options = []

        # Open chest option
        if not self.chest_opened:
            if self.is_boss:
                name = self.local("open_boss_chest")
            else:
                name = self.local("open_chest", chest_type=self.chest_type)
            options.append(Option(
                name=name,
                actions=[OpenChestAction(self)]
            ))
        if self.chest_opened or not self.is_boss:
            options.append(Option(
                name=self.local("leave"),
                actions=[LeaveRoomAction(room=self)]
            ))

        return InputRequestAction(
            title=self.local("boss_title") if self.is_boss else self.local("title"),
            options=options
        )
