"""
Victory room - handles end-of-act victory and Act 4 transition logic.

In Act 3:
- Checks if player has all 3 keys (ruby, emerald, sapphire)
- With keys: Transitions to Act 4
- Without keys: Game victory

In Act 4:
- Final victory (Corrupt Heart defeated)
"""
from tui.print_utils import tui_print
from utils.result_types import GameTerminalState
from localization import t
from rooms.base import Room
from utils.types import RoomType


class VictoryRoom(Room):
    """
    Victory room that checks keys and handles Act 4 transition.

    - Act 3 without keys: Game victory
    - Act 3 with keys: Transition to Act 4
    - Act 4: Final game victory
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.room_type = RoomType.VICTORY

    def enter(self):
        from engine.game_state import game_state

        if game_state.current_act == 4:
            self._handle_act4_victory()
            return GameTerminalState.GAME_WIN

        if game_state.current_act == 3:
            if game_state.has_all_keys:
                self._handle_act4_transition()
                self.should_leave = True
                return None
            else:
                self._handle_act3_victory()
                return GameTerminalState.GAME_WIN

        return None

    def leave(self):
        from engine.game_state import game_state

        super().leave()
        if game_state.current_room is self and game_state.current_act == 3 and game_state.has_all_keys:
            game_state.current_act = 4
            game_state.floor_in_act = 0

    def _handle_act3_victory(self):
        from engine.game_state import game_state
        tui_print(t('ui.act3_victory',
               default='\n=== The Spire Falls! ==='))
        tui_print(t('ui.act3_victory_message',
               default='You have defeated the Act 3 boss and conquered the Spire!'))
        tui_print(t('ui.keys_hint',
               default='(Collect all three keys to challenge the Heart in Act 4)'))

    def _handle_act4_transition(self):
        from engine.game_state import game_state
        tui_print(t('ui.keys_collected',
               default='\n=== The Three Keys Resonate! ==='))
        tui_print(t('ui.keys_collected_message',
               default='With the Ruby, Emerald, and Sapphire keys in hand,'))
        tui_print(t('ui.heart_entrance',
               default='you unlock the path to the Corrupt Heart...'))

    def _handle_act4_victory(self):
        tui_print(t('ui.heart_defeated',
               default='\n=== THE CORRUPT HEART FALLS! ==='))
        tui_print(t('ui.heart_defeated_message',
               default='The source of the Spire\'s corruption is destroyed!'))
        tui_print(t('ui.true_victory',
               default='You have achieved TRUE VICTORY!'))
