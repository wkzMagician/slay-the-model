"""
Global game state management for persistent data

Global action queue architecture:
- All rooms, events, and combat share the same global action_queue
- Use game_state.execute_all_actions() to execute queued actions
- No individual action queues in rooms/events/combat
"""
from typing import List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from actions.base import Action
    from engine.card_pools import CardPools

from engine.input_protocol import InputRequest, InputSubmission
from engine.message_bus import MessageBus
from engine.runtime_context import RuntimeContext
from engine.event_pool_state import EventPoolState
from engine.random_streams import RandomStreams, using_streams
from utils.result_types import GameTerminalState
from config.game_config import GameConfig
import os
import time
from copy import copy
from uuid import uuid4

from rooms.base import Room
from .combat_state import CombatState
from .combat import Combat
from player.player_factory import create_player

# Constants for multi-act support
MAX_ACTS = 4

class GameState:
    """Global game state containing all persistent game data"""

    def __init__(self):
        # Multi-act game progress
        self.current_act: int = 1          # Current act (1-4)
        self.floor_in_act: int = 0         # Floor within current act (0-17)
        self.ascension: int = 0            # Ascension level (0-20, 0 = no ascension) - set after config load

        # Keys for Act 4 access (defeat act 3 boss with all 3 keys to enter act 4)
        self.ruby_key: bool = False        # From boss relic
        self.emerald_key: bool = False     # From chest
        self.sapphire_key: bool = False    # From specific events (already tracked)

        # Configuration
        config_path = os.path.join(os.path.dirname(__file__), "..", "config", "game_config.yaml")
        self.config = GameConfig.load(config_path)
        self.config.resolve_seed(int(time.time()))
        self.random_streams = RandomStreams(self.config.seed)
        
        from localization import set_language
        set_language(self.config.language)
        
        # Ascension from config
        self.ascension = self.config.ascension

        # Track obtained relics (global, even if removed later)
        self.obtained_relics: set = set()
        
        # Event stack for nested event contexts
        self.event_stack = []

        # Neo blessing effects
        self.neow_blessing_active = False
        self.neow_blessing_combat_count = 0

        # Key tracking for treasure events
        self.sapphire_key_picked = False
        self.skip_to_boss = False

        # Tiny Chest relic tracking
        self.event_room_counter = 0

        # Gold spending tracking for MawBank relic
        self.gold_spent_in_shop = 0
        self.card_removal_price = 75

        # Original signed cardBlizzRandomizer; legacy counter maps to 5-offset.
        self.card_rarity_offset = 5
        self.card_pools: Optional["CardPools"] = None  # lazy, run-owned

        # Potion drop chance (40% base, -10% after drop, +10% after no drop)
        self.potion_drop_chance = 40

        # Normal encounter counter for encounter pool selection
        # First 3 encounters use easy pool, rest use hard pool
        self.normal_encounters_fought = 0
        
        # Encounter history for constraint rules
        # Same encounter cannot appear in next 2 encounters
        self.encounter_history: List[str] = []
        
        # Elite history for elite constraint rules
        # Same elite cannot appear twice in a row
        self.elite_history: List[str] = []

        # Current room tracking
        self.current_room: Optional[Room] = None
        self.checkpoint_id = uuid4()
        self.room_checkpoint_pending = False
        self._checkpoint_bytes: bytes | None = None
        self.checkpoint_phase: str | None = None
        
        # Global action queue - shared across all rooms and events
        from actions.base import ActionQueue
        self.action_queue = ActionQueue()
        self.pending_card_plays = []
        self.active_card_plays = []
        self.pending_turn_end_cards = []
        self.pending_turn_start_actions = []
        self.message_bus = MessageBus()
        
        # Current combat (None when not in combat)
        self.current_combat: Optional[Combat] = None
        self.combat_state = None
        self._initialized = True
        # AI Decision Engine (initialized if in AI mode with valid config)
        self.decision_engine = None
        if self.config.mode == "ai" and self.config.ai.get("api_key"):
            from ai.ai_interface import LLMDecisionEngine
            self.decision_engine = LLMDecisionEngine(self.config.ai, debug=True)
        
        
        # game setup
        self.event_pool_state = EventPoolState(self.config.seed, self.random_streams["event"])
        # character
        with using_streams(self.random_streams):
            self.player = create_player(self.config.character, ascension=self.ascension)
        from relics.boss_pool import BossRelicPool
        from relics.pools import RelicPools
        pool_seeds = self.random_streams.initialize_relic_pool_seeds()
        self.relic_pools = RelicPools(pool_seeds)
        self.boss_relic_pool = BossRelicPool(self.config.seed, child_seed=pool_seeds["boss"], pools=self.relic_pools)
        
        # temp value for select result
        self.last_select_idx = -1
        self.runtime_context = RuntimeContext(game_state=self)
        self.pending_input_request = None
        self.terminal_state = None

    def __getstate__(self) -> dict:
        """Capture gameplay state without live input, callbacks or an API client."""
        transient = {
            "action_queue", "active_card_plays", "pending_card_plays", "pending_turn_end_cards",
            "pending_turn_start_actions", "pending_input_request", "terminal_state", "event_stack",
            "decision_engine", "message_bus", "runtime_context", "room_checkpoint_pending", "_checkpoint_bytes",
        }
        snapshot = {
            key: value for key, value in vars(self).items()
            if key not in transient and not callable(value)
        }
        config = copy(self.config)
        config.ai = {**config.ai, "api_key": ""}
        snapshot["config"] = config
        return snapshot

    def __setstate__(self, snapshot: dict) -> None:
        from actions.base import ActionQueue

        vars(self).update(snapshot)
        vars(self).pop("run_history", None)
        if "checkpoint_id" not in snapshot:
            self.checkpoint_id = uuid4()
        self.room_checkpoint_pending = False
        self._checkpoint_bytes = None
        self.action_queue = ActionQueue()
        self.active_card_plays = []
        self.pending_card_plays = []
        self.pending_turn_end_cards = []
        self.pending_turn_start_actions = []
        self.pending_input_request = None
        self.terminal_state = None
        self.event_stack = []
        self.decision_engine = None
        self.message_bus = MessageBus()
        self.runtime_context = RuntimeContext(game_state=self)

    @property
    def card_chance_common_counter(self) -> int:
        return 5 - self.card_rarity_offset

    @card_chance_common_counter.setter
    def card_chance_common_counter(self, value: int) -> None:
        self.card_rarity_offset = max(-40, min(5, 5 - int(value)))

    def begin_run(self) -> None:
        self.event_pool_state.reset(self.config.seed)
        self.checkpoint_id = uuid4()
        self.room_checkpoint_pending = False
        self._checkpoint_bytes = None
        self.checkpoint_phase = None

    def publish_message(self, message, *, followups: list["Action"] | None = None) -> None:
        """Publish a runtime message and append its actions to the chosen queue."""
        actions = self.message_bus.publish(message)
        if followups is None:
            self.action_queue.add_actions(actions)
        else:
            followups.extend(actions)

    def add_action(self, action, to_front: bool = False) -> None:
        """Queue a single action through the runtime scheduler."""
        self.action_queue.add_action(action, to_front=to_front)

    def add_actions(self, actions, to_front: bool = False) -> None:
        """Queue multiple actions through the runtime scheduler."""
        self.action_queue.add_actions(actions, to_front=to_front)

    def request_input(self, request) -> None:
        """Pause action driving until input is resolved."""
        self.pending_input_request = request

    def set_terminal_state(self, result: GameTerminalState) -> None:
        """Publish a terminal runtime state for the outer driver."""
        self.terminal_state = result

    def message_participants(self, enemies=None, include_hand: bool = False, hand=None) -> List:
        """Build the standard runtime participant list for message dispatch."""
        return self.runtime_context.message_participants(
            enemies=enemies,
            include_hand=include_hand,
            hand=hand,
        )
    
    def _get_floors_in_act(self, act: int) -> int:
        """
        Get actual floor count for specified act.
        
        Args:
            act: Act number (1-4)
            
        Returns:
            Number of floors in this act
        """
        if act == 4:
            return 6  # Entry at the previous victory room, then five room transitions.
        elif act == 3 and self.ascension >= 20:
            return 19  # Act 3 A20+: 19 floors (0-18)
        else:
            return 18  # Default: 18 floors (0-17)
        
    def _get_max_floor_in_act(self, act: int) -> int:
        return self._get_floors_in_act(act) - 1
    
    def get_true_floor(self) -> int:
        """
        Get absolute floor number across all acts.
        
        Calculates the total floor count by summing all previous acts'
        floor counts plus the current floor within this act.
        
        Returns:
            Absolute floor number (0-indexed)
        """
        total = 0
        for act in range(1, self.current_act):
            total += self._get_max_floor_in_act(act)
        total += self.floor_in_act
        return total
    
    @property
    def current_floor(self) -> int:
        """Total floor count across all acts (for backward compatibility and display)."""
        return self.get_true_floor()

    @property
    def combat(self) -> Optional[Combat]:
        """Backward-compatible alias for current combat instance."""
        return self.current_combat

    @combat.setter
    def combat(self, value: Optional[Combat]):
        self.current_combat = value
    
    @current_floor.setter
    def current_floor(self, value: int):
        """Setter for backward compatibility - derives act and floor_in_act from total."""
        # Calculate which act this floor belongs to
        total = value
        self.current_act = 1
        
        # Subtract each act's floors until we find the right one
        while total >= self._get_max_floor_in_act(self.current_act):
            total -= self._get_max_floor_in_act(self.current_act)
            self.current_act += 1
        
        # Remaining floors is floor_in_act
        self.floor_in_act = total

    def set_floor_from_map_row(self, act: int, row: int) -> None:
        """Keep the room in its own chapter at a shared absolute floor."""
        self.current_act = act
        # Act 4 starts before its first map row, the campfire.
        self.floor_in_act = row + (1 if act == 4 else 0)
    
    def has_key(self, key_type: type) -> bool:
        return self.player is not None and any(isinstance(relic, key_type) for relic in self.player.relics)

    @property
    def has_all_keys(self) -> bool:
        """Check if player has all 3 key relics for Act 4 access."""
        from relics.global_relics.special import RedKey, BlueKey, GreenKey
        
        return all(self.has_key(key) for key in (RedKey, BlueKey, GreenKey))
    
    def advance_floor(self):
        """
        Advance to next floor within act.
        Returns True if act completed (reached floor 17, boss treasure).
        """
        self.floor_in_act += 1
    
    def advance_act(self) -> bool:
        """
        Resolve a confirmed act transition after boss rewards.
        Returns True if game completed (after act 4 or act 3 without keys).
        Otherwise heals and resets counters; the flow initializes the next map.
        current_act already identifies the destination act at this point.
        """
        # Check if can enter act 4
        if self.current_act == 4:
            if not self.has_all_keys:
                # No keys - game complete after act 3
                return True
            # Has keys - continue to act 4
        
        if self.current_act > MAX_ACTS:
            return True  # Game complete after act 4

        # Boss rewards have resolved and the run will actually enter another act.
        # Heal through the normal hooks, including Mark of Bloom and powers.
        from actions.combat import HealAction
        missing_hp = max(0, self.player.max_hp - self.player.hp)
        amount = (missing_hp * 3 + 2) // 4 if self.ascension >= 5 else self.player.max_hp
        self.action_queue.add_action(HealAction(amount=amount, target=self.player))
        self.drive_actions()
        
        # Reset act-specific counters
        self.normal_encounters_fought = 0
        self.encounter_history = []
        self.elite_history = []
        
        # Reset potion drop chance for new act
        self.potion_drop_chance = 40
        
        # self.initialize_map() # reset map
        
        return False
    
    def initialize_map(self):
        """Initialize map system for current act."""
        from map import MapManager
        
        self.event_pool_state.enter_act(self.current_act)
        self.random_streams.enter_act(self.current_act)
        self.map_manager = MapManager(self.random_streams.map_seed(self.current_act),
                                      act_id=self.current_act, random_streams=self.random_streams)
        self.map_manager.encounter_pool.prepare_chapter(
            seen_bosses=getattr(self.config, "seen_bosses", None),
            daily_run=getattr(self.config, "daily_run", False))
        self.map_data = self.map_manager.generate_map()

    def execute_all_actions(self):
        """Backward-compatible alias for the explicit scheduler loop."""
        return self.drive_actions()

    def drive_actions(self):
        """Run actions until queue drains or the game reaches a terminal state."""
        while True:
            if self.terminal_state is not None:
                self.room_checkpoint_pending = False
                result = self.terminal_state
                self.terminal_state = None
                self.pending_turn_start_actions = []
                from actions.card_play_lifecycle import cleanup_terminal_card_plays
                cleanup_terminal_card_plays()
                return result

            if self.pending_input_request is not None:
                request = self.pending_input_request
                self.pending_input_request = None
                submission = self.resolve_input_request(request)
                if submission.actions:
                    self.action_queue.add_actions(submission.actions, to_front=True)
                continue

            if self.action_queue.is_empty():
                # Original preTurnActions follow ordinary actions, before
                # cardQueue auto-play. Opening innate overflow uses this lane.
                turn_start = getattr(self, "pending_turn_start_actions", [])
                if turn_start:
                    self.action_queue.add_action(turn_start.pop(0))
                    continue
                from actions.card_play_lifecycle import finalize_card_play
                from actions.combat_cards import PlayCardAction

                active = getattr(self, "active_card_plays", [])
                if active:
                    finalize_card_play(active.pop(0))
                    continue
                pending = getattr(self, "pending_card_plays", [])
                if pending:
                    request = pending.pop(0)
                    combat = self.current_combat
                    monsters_finished = (combat is not None and bool(combat.enemies)
                        and all(enemy.is_dead() and not getattr(enemy, "half_dead", False)
                                for enemy in combat.enemies))
                    if (combat is None or combat.combat_ended or monsters_finished
                            or self.player.is_dead() or getattr(self.player, "half_dead", False)
                            or combat.combat_state.current_phase in
                            {"player_end", "enemy_action", "enemy_end"}):
                        request.cancelled = True
                        finalize_card_play(request)
                    else:
                        PlayCardAction(request.card, is_auto=True, ignore_energy=True,
                                       request=request).execute()
                    continue
                # Ordinary actions and their reactions precede cardQueue.
                # Keep hand requests cancellable until the effect starts.
                turn_end = getattr(self, "pending_turn_end_cards", [])
                if turn_end:
                    request = turn_end.pop(0)
                    combat = self.current_combat
                    finished = (combat is None or combat.combat_ended
                                or not combat.enemies
                                or all(enemy.is_dead() for enemy in combat.enemies))
                    if not finished and not self.player.is_dead():
                        hand = self.player.card_manager.get_pile("hand")
                        if any(card is request.card for card in hand):
                            request.effect.execute()
                    continue
                if self.current_combat is not None and self.player is not None:
                    hooks = (getattr(relic, "on_card_queue_idle", None) for relic in self.player.relics)
                    if any(hook() for hook in hooks if callable(hook)):
                        continue
                if self.room_checkpoint_pending:
                    from engine.run_checkpoint import save_boundary

                    self.room_checkpoint_pending = False
                    room = self.current_room
                    if room is not None and getattr(room, "is_boss", False):
                        # Floor-climb effects finish before the chest reserves its rewards.
                        room.init()
                    save_boundary(self, "enter_room")
                return None

            self.action_queue.execute_next()

    def resolve_input_request(self, request: InputRequest) -> InputSubmission:
        """Resolve one declarative input request based on the configured mode."""
        return self.runtime_context.resolve_input_request(request)

    def _augment_human_options(self, request: InputRequest) -> List:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_augment_human_options(request)

    def _resolve_human_selection(self, request: InputRequest) -> List[int]:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_resolve_human_selection(request)

    def _resolve_ai_selection(self, request: InputRequest) -> List[int]:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_resolve_ai_selection(request)

    def _resolve_debug_selection(self, request: InputRequest) -> List[int]:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_resolve_debug_selection(request)

    def _resolve_debug_selection_with_heuristics(
        self,
        options: List,
        actual_max_select: int,
    ) -> Optional[List[int]]:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_resolve_debug_selection_with_heuristics(
            options,
            actual_max_select,
        )

    def _score_debug_option(self, option) -> int:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_score_debug_option(option)

    def _parse_selection_input(
        self,
        raw_input: str,
        option_count: int,
        max_select: int,
        must_select: bool,
    ) -> Optional[List[int]]:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_parse_selection_input(
            raw_input=raw_input,
            option_count=option_count,
            max_select=max_select,
            must_select=must_select,
        )

    def _build_submission(self, options: List, selected_indices: List[int]) -> InputSubmission:
        """Backward-compatible wrapper around runtime selection helpers."""
        return self.runtime_context.default_build_submission(options, selected_indices)

_GAME_STATE_RUNTIME_HOOK_WRAPPERS = {
    "resolve_input_request": GameState.resolve_input_request,
    "_augment_human_options": GameState._augment_human_options,
    "_resolve_human_selection": GameState._resolve_human_selection,
    "_resolve_ai_selection": GameState._resolve_ai_selection,
    "_resolve_debug_selection": GameState._resolve_debug_selection,
    "_resolve_debug_selection_with_heuristics": GameState._resolve_debug_selection_with_heuristics,
    "_score_debug_option": GameState._score_debug_option,
    "_parse_selection_input": GameState._parse_selection_input,
    "_build_submission": GameState._build_submission,
}

# Global game state instance
game_state = GameState()

