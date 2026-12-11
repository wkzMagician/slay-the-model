"""
Combat logic class - independent from rooms.
Can be triggered by CombatRoom or Events.
Uses global action queue for action management.
"""
from utils.card_display import draw_pile_display_order
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from typing import Any, List, cast
from engine.runtime_events import emit_text as tui_print
from actions.base import Action
from actions.card import DiscardCardAction, ExhaustCardAction
from actions.combat import EndTurnAction
from actions.display import DisplayTextAction, InputRequestAction
from enemies.base import Enemy
from utils.option import Option
from utils.result_types import GameTerminalState
from utils.types import CombatType, StatusType
from localization import LocalStr, Localizable, t
from engine.messages import (
    CombatEndedMessage,
    CombatStartedMessage,
    CombatPreDrawMessage,
    PlayerTurnPostDrawMessage,
    PlayerTurnEndedMessage,
    PlayerEndPowersMessage,
    PlayerTurnStartedMessage,
    RoundEndedMessage,
)

class Combat(Localizable):
    """
    Combat logic class - handles combat independently from room system.

    Can be triggered by:
    - CombatRoom (normal battles)
    - Events (event-based combat)
    Uses global action queue from game_state for action management.
    """

    def __init__(self, enemies: List[Enemy], combat_type: CombatType = CombatType.NORMAL):
        """
        Initialize combat.

        Args:
            enemies: List of enemy instances
            combat_type: Type of combat (Normal/Elite/Boss), used for relic effects
        """
        self.enemies = enemies
        self.combat_type = combat_type
        
        # Combat state
        from .combat_state import CombatState
        self.combat_state = CombatState()
        
        # Combat control flags
        self.combat_ended = False
        self.player_turn_ended = False
        self._opening_draw_queued = False
        self._opening_extra_draw = 0

    event_elite_trigger = False
    stolen_gold = 0

    @property
    def elite_trigger(self) -> bool:
        return self.combat_type == CombatType.ELITE or self.event_elite_trigger

    def add_enemy(self, enemy: Enemy):
        """Add an enemy to combat."""
        if enemy in self.enemies:
            return
        position = enemy.formation_position
        if position is None:
            self.enemies.append(enemy)
        else:
            index = sum((existing.formation_position or 0) < position for existing in self.enemies)
            self.enemies.insert(index, enemy)

    def open_formation_positions(self, positions: tuple[int, ...]) -> list[int]:
        occupied = {enemy.formation_position for enemy in self.enemies if not enemy.is_dead()}
        return [position for position in positions if position not in occupied]

    def remove_enemy(self, enemy: Enemy):
        """Remove an enemy from combat (e.g., when killed)."""
        if enemy in self.enemies:
            self.enemies.remove(enemy)
        
        # Localization
        self.localization_prefix = "combat"

    def _message_participants(self, enemies=None, include_hand=False, hand=None):
        from engine.game_state import game_state

        alive_enemies = enemies if enemies is not None else [e for e in self.enemies if e.hp > 0]
        return game_state.message_participants(
            enemies=alive_enemies,
            include_hand=include_hand,
            hand=hand,
        )

    @staticmethod
    def _format_stance(player) -> str | None:
        status_manager = getattr(player, "status_manager", None)
        if status_manager is None:
            return None
        status = getattr(status_manager, "status", None)
        if status is None:
            return None
        status_raw = str(getattr(status, "value", status))
        status_value = status_raw.lower()
        return t(f"ui.status.{status_value}", default=status_raw)

    @staticmethod
    def _format_orb_name(orb) -> str:
        local = getattr(orb, "local", None)
        if callable(local):
            try:
                return str(cast(Any, local("name")).resolve())
            except Exception:
                pass
        name = orb.__class__.__name__
        return name[:-3] if name.endswith("Orb") else name

    @staticmethod
    def _format_orb_value(orb, passive: bool) -> int | str | None:
        attr_names = (
            ("passive_damage", "passive_block", "passive_energy_gain", "base_charge")
            if passive
            else ("evoke_damage", "evoke_block", "evoke_energy_gain", "charge")
        )
        for attr_name in attr_names:
            value = getattr(orb, attr_name, None)
            if value is not None:
                return value
        return None

    def start(self) -> GameTerminalState:
        """
        Start combat execution.

        Returns:
            Execution result: WIN / LOSE / ESCAPE / EXIT
        """
        from engine.game_state import game_state

        # Initialize combat state
        self._init_combat()

        # Display combat start message
        game_state.action_queue.add_action(DisplayTextAction(
            text_key="combat.enter"
        ))
        try:
            result = game_state.drive_actions()
            if result is not None:
                return result

            self.combat_state.current_phase = "player_start"
            while True:
                result = self._execute_next_phase()
                if result is not None:
                    return result
        finally:
            # End-of-combat healing resolves inside the loop; rewards and later
            # rooms must not inherit combat-only healing modifiers.
            self.combat_ended = True

    def _execute_next_phase(self) -> GameTerminalState | None:
        """Advance combat by exactly one explicit phase transition."""
        phase = self.combat_state.current_phase

        if phase == "player_start":
            return self._execute_player_start_phase()
        if phase == "player_action":
            return self._execute_player_action_phase()
        if phase == "player_end":
            return self._execute_player_end_phase()
        if phase == "enemy_action":
            return self.execute_enemy_phase()
        if phase == "enemy_end":
            self.combat_state.current_phase = "player_start"
            return None

        raise ValueError(f"Unknown combat phase: {phase}")

    def _execute_player_start_phase(self):
        """Resolve start-of-turn effects, then hand off to player action phase."""
        from engine.game_state import game_state

        self._start_player_turn()
        result = game_state.drive_actions()
        if result is not None:
            return result

        result = self._check_combat_end()
        if result is not None:
            return result

        self.combat_state.current_phase = "player_action"
        return None

    def _execute_player_action_phase(self):
        """Issue exactly one player decision request and resolve it."""
        from engine.game_state import game_state

        self._print_combat_state()
        self._build_player_action()

        result = game_state.drive_actions()
        if result is not None:
            return result

        result = self._check_combat_end()
        if result is not None:
            return result

        if self.combat_state.current_phase == "player_action":
            return None

        return self._end_player_phase()

    def _execute_player_end_phase(self):
        """Compatibility hook for explicit player end phase progression."""
        return self._end_player_phase()
    
    def _build_player_action(self):
        """Build available player actions during player phase"""
        from engine.game_state import game_state
        actions = []

        # 1. Display combat information
        from localization import t, LocalStr
        from utils.types import CombatType, TargetType

        # Get player info
        player = game_state.player
        enemies = self.enemies

        # Build status string
        status_parts = []
        status_parts.append(f"{t('ui.player_hp', default='Player HP')}: {player.hp}/{player.max_hp}")
        status_parts.append(f"{t('ui.player_block', default='Block')}: {player.block}")
        status_parts.append(f"{t('ui.player_energy', default='Energy')}: {player.energy}/{player.max_energy}")

        # Get enemy info
        for enemy in enemies:
            status_parts.append(f"{t('ui.enemy_hp', default='Enemy HP')}: {enemy.hp}/{enemy.max_hp}")
            status_parts.append(f"{t('ui.enemy_block', default='Block')}: {enemy.block}")

        actions.append(DisplayTextAction(text_key="combat.display"))
        
        # 2. Build InputRequestAction for cards in hand
        hand = game_state.player.card_manager.get_pile("hand")
        options: List[Option] = []
        for card in hand:
            # can_play returns tuple (bool, Optional[str])
            can_play_result, reason = card.can_play()
            if can_play_result:
                # Use PlayCardAction to properly handle energy cost and card removal
                from actions.combat import PlayCardAction
                options.append(Option(
                    name=card.info(),
                    actions=[PlayCardAction(card=card)]
                ))
        
        # 3. Build InputRequestAction for potions
        from actions.combat import UsePotionAction
        for potion in game_state.player.potions:
            if getattr(potion, "event_locked", False):
                continue
            if not getattr(potion, "can_be_used_actively", True):
                continue

            potion_target_type = getattr(potion, "target_type", None)
            potion_target = game_state.player if potion_target_type == TargetType.SELF else None
            can_use_targets = [potion_target] if potion_target is not None else list(enemies)
            if not potion.can_use(can_use_targets):
                continue

            options.append(Option(
                name=LocalStr(potion.info()),
                actions=[UsePotionAction(potion=potion, target=potion_target)]
            ))
            
        # 4. Add option to end turn
        options.append(Option(
            name=LocalStr("combat.end_turn"),
            actions=[EndTurnAction()]
        ))
        
        actions.append(InputRequestAction(
            options=options,
            title=LocalStr("combat.choose_action")
        ))
            
        game_state.action_queue.add_actions(actions)

    def _print_combat_state(self):
        """Print detailed combat state for player feedback"""
        from engine.game_state import game_state
        from localization import t
        from tui import get_app, is_tui_mode

        # TUI display panel: single-overwrite combat snapshot
        if is_tui_mode():
            app = get_app()
            if app:
                from tui.handlers.display_handler import DisplayHandler
                DisplayHandler(app).display_combat(self, game_state)

        player = game_state.player
        hand = game_state.player.card_manager.get_pile("hand")
        draw_pile = list(game_state.player.card_manager.get_pile("draw_pile"))
        discard_pile = list(game_state.player.card_manager.get_pile("discard_pile"))
        has_frozen_eye = any(
            getattr(relic, "idstr", None) == "FrozenEye"
            for relic in game_state.player.relics
        )

        # Print combat status
        tui_print(f"\n{t('combat.display', default='--- Combat Status ---')}")
        tui_print(f"{t('ui.player_hp', default='HP')}: {player.hp}/{player.max_hp}")
        tui_print(f"{t('ui.player_block', default='Block')}: {player.block}")
        tui_print(f"{t('ui.player_energy', default='Energy')}: {player.energy}/{player.max_energy}")
        stance_text = self._format_stance(player)
        if stance_text:
            tui_print(f"{t('ui.stance', default='Stance')}: {stance_text}")

        orb_manager = getattr(player, "orb_manager", None)
        if orb_manager is not None:
            orbs = list(getattr(orb_manager, "orbs", []) or [])
            tui_print(
                f"{t('ui.orbs', default='Orbs')} "
                f"({len(orbs)}/{getattr(orb_manager, 'max_orb_slots', len(orbs))}):"
            )
            for orb in orbs:
                orb_name = self._format_orb_name(orb)
                passive_value = self._format_orb_value(orb, passive=True)
                evoke_value = self._format_orb_value(orb, passive=False)
                tui_print(
                    f"  {orb_name} | "
                    f"{t('ui.passive', default='Passive')}: {passive_value} | "
                    f"{t('ui.evoke', default='Evoke')}: {evoke_value}"
                )
        
        # Print hand
        tui_print(f"\n{t('ui.hand', default='Hand')} ({len(hand)}):")
        for i, card in enumerate(hand):
            tui_print(f"  [{i+1}] {card.info()}")

        draw_display = draw_pile_display_order(draw_pile, reveal_order=has_frozen_eye)
        draw_text = ", ".join(card.display_name.resolve() for card in draw_display)
        discard_text = ", ".join(card.display_name.resolve() for card in discard_pile)
        tui_print(f"\n{t('ui.draw_pile', default='Draw Pile')} ({len(draw_pile)}): {draw_text}")
        tui_print(
            f"{t('ui.discard_pile', default='Discard Pile')} "
            f"({len(discard_pile)}): {discard_text}"
        )
        
        # Print player powers with descriptions
        if player.powers:
            tui_print(f"\n{t('ui.powers', default='Powers')}:")
            for power in player.powers:
                power_name = power.local("name").resolve()
                power_desc = power.local("description", amount=power.amount).resolve() if hasattr(power, 'local') else ""
                # Show duration for powers with amount=None and valid duration
                display_amount = power.amount if power.amount is not None else power.duration
                if display_amount and display_amount > 0:
                    tui_print(f"  {power_name} x{display_amount}")
                else:
                    tui_print(f"  {power_name}")
                # Print description on new line if available and not a raw key
                if power_desc and not power_desc.startswith(power.localization_prefix if hasattr(power, 'localization_prefix') else ""):
                    tui_print(f"    {power_desc}")
        
        # Print enemies state
        tui_print(f"\n{t('combat.enemies', default='=== Enemies ===')}")
        for i, enemy in enumerate(self.enemies):
            enemy_name = enemy.local("name").resolve()
            tui_print(f"\n{enemy_name}:")  # Show enemy name instead of "Enemy 1:"
            tui_print(f"  {t('ui.enemy_hp', default='HP')}: {enemy.hp}/{enemy.max_hp}")
            tui_print(f"  {t('ui.enemy_block', default='Block')}: {enemy.block}")
            
            # Print enemy powers with descriptions
            if enemy.powers:
                tui_print(f"  {t('ui.powers', default='Powers')}:")
                for power in enemy.powers:
                    power_name = power.local("name").resolve()
                    power_desc = power.local("description", amount=power.amount).resolve() if hasattr(power, 'local') else ""
                    # Show duration for powers with amount=None and valid duration
                    display_amount = power.amount if power.amount is not None else power.duration
                    if display_amount and display_amount > 0:
                        tui_print(f"    {power_name} x{display_amount}")
                    else:
                        tui_print(f"    {power_name}")
                    # Print description on new line if available and not a raw key
                    if power_desc and not power_desc.startswith(power.localization_prefix if hasattr(power, 'localization_prefix') else ""):
                        tui_print(f"      {power_desc}")
            
            # Print enemy intention (hidden if player has RunicDome)
            has_runic_dome = any(r.__class__.__name__ == "RunicDome" for r in game_state.player.relics)
            if enemy.current_intention and not has_runic_dome:
                intention = enemy.current_intention
                intention_text = self._safe_intention_text(intention)
                tui_print(f"  {t('ui.intention', default='Intention')}: {intention_text}")
        
        tui_print()  # Empty line for readability

    def _end_player_phase(self):
        """
        End player phase.

        Returns:
            terminal state if combat ends, None otherwise
        """
        from engine.game_state import game_state

        self.player_turn_ended = True
        # Relics, pre-card powers and orbs precede queued end-of-turn cards.
        alive_enemies = [e for e in self.enemies if e.hp > 0]
        hand = game_state.player.card_manager.get_pile("hand")
        publish_message(
            PlayerTurnEndedMessage(
                owner=game_state.player,
                enemies=alive_enemies,
                hand_cards=list(hand),
                early_only=True,
            )
        )
        result = game_state.drive_actions()
        if result is not None:
            return result

        if game_state.player.is_dead():
            return GameTerminalState.GAME_LOSE
        publish_message(PlayerEndPowersMessage(owner=game_state.player))
        result = game_state.drive_actions()
        if result is not None:
            return result

        # Process player powers: remove expired ones after the turn-end hooks have ticked durations.
        powers_to_remove = []
        for power in game_state.player.powers:
            if power.duration == 0:
                powers_to_remove.append(power)
        
        # Remove expired powers
        for power in powers_to_remove:
            game_state.player.remove_power(power)

        # End-of-turn hand resolution: Ethereal cards exhaust; then discard non-retained
        # (Runic Pyramid only prevents discarding non-Ethereal cards, not Ethereal exhaust).
        has_runic_pyramid = any(r.__class__.__name__ == "RunicPyramid" for r in game_state.player.relics)
        if game_state.player.card_manager:
            hand = game_state.player.card_manager.get_pile("hand").copy()
            for card in hand:
                if getattr(card, "ethereal", False):
                    game_state.action_queue.add_action(
                        ExhaustCardAction(card=card, source_pile="hand")
                    )
                    continue
                if getattr(card, "retain", False) or getattr(card, "retain_this_turn", False):
                    setattr(card, "retain_this_turn", False)
                    continue
                if has_runic_pyramid:
                    continue
                game_state.action_queue.add_action(
                    DiscardCardAction(card=card, source_pile="hand", trigger_effects=False)
                )


        result = game_state.drive_actions()
        if result is not None:
            return result
        self.combat_state.current_phase = "enemy_action"
        return result

    def execute_enemy_phase(self):
        """
        Execute enemy phase.

        Returns:
            terminal state if combat ends, None otherwise
        """
        from engine.game_state import game_state
        from localization import t

        self.player_turn_ended = True

        if getattr(self.combat_state, "skip_enemy_turn_once", False):
            self.combat_state.skip_enemy_turn_once = False
            self.combat_state.current_phase = "enemy_end"
            return None

        # An actual enemy phase consumes the opening preservation even when
        # a component caller did not drive the initial player-start phase.
        self.combat_state.preserve_enemy_intent_once = False

        # Print enemy turn header
        tui_print(f"\n{t('ui.enemy_turn', default='=== Enemy Turn ===')}")

        # DEBUG: Print combat state at start of enemy phase
        # _debug_print_combat_state("ENEMY_PHASE_START", self.enemies)

        for enemy in tuple(self.enemies):
            if enemy not in self.enemies or enemy.is_dead():
                continue
            if not enemy.has_power("Barricade"):
                enemy.block = 0
            for power in enemy.powers[:]:
                start_result = power.on_turn_start()
                if start_result:
                    game_state.action_queue.add_actions(start_result)
        result = game_state.drive_actions()
        if result is not None:
            return result

        # Only enemies present when monster actions are queued can act this round.
        for enemy in tuple(self.enemies):
            if enemy not in self.enemies or enemy.is_dead():
                continue

            # Print enemy intention before executing (hidden if player has RunicDome)
            has_runic_dome = any(r.__class__.__name__ == "RunicDome" for r in game_state.player.relics)
            if not has_runic_dome:
                enemy_name = self._safe_localized_name(enemy)
                intent_desc = self._safe_intention_text(enemy.current_intention)
                if intent_desc:
                    tui_print(f">> {t('combat.enemy_intends', default='Enemy')} [{enemy_name}] {t('combat.intends_to', default='intends to')}: {intent_desc}")
            result = enemy.execute_intention()
            if result:
                game_state.action_queue.add_actions(result)
            result = game_state.drive_actions()
            if result is not None:
                return result
            if enemy not in self.enemies or enemy.is_dead():
                continue

            enemy.advance_intention_after_turn(game_state.current_floor)

        for enemy in tuple(self.enemies):
            if enemy not in self.enemies or enemy.is_dead():
                continue
            for power in enemy.powers[:]:
                end_result = power.on_turn_end()
                if end_result:
                    game_state.action_queue.add_actions(end_result)
                if power.duration == 0:
                    enemy.remove_power(power)
        result = game_state.drive_actions()
        if result is not None:
            return result

        alive_enemies = [enemy for enemy in self.enemies if not enemy.is_dead()]
        publish_message(
            RoundEndedMessage(
                owner=game_state.player,
                enemies=alive_enemies,
            )
        )
        result = game_state.drive_actions()
        if result is not None:
            return result
        self.combat_state.current_phase = "enemy_end"
        return result
    
    @staticmethod
    def _safe_localized_name(localizable) -> str:
        """Resolve a localized name, falling back to readable identifiers."""
        resolved = localizable.local("name").resolve() if hasattr(localizable, "local") else ""
        if resolved and not resolved.startswith(("enemies.", "powers.")):
            return resolved
        return getattr(localizable, "name", None) or localizable.__class__.__name__

    @staticmethod
    def _safe_intention_text(intention) -> str:
        """Resolve an intention description, falling back to the intention name."""
        if not intention:
            return ""
        resolved = intention.description.resolve()
        if resolved and not resolved.startswith("enemies.") and resolved != "description":
            return resolved
        return getattr(intention, "name", "Unknown Intention")
    
    def _remove_dead_enemies(self):
        """Remove dead enemies from the list"""
        self.enemies = [e for e in self.enemies if not e.is_dead()]
    
    def _check_combat_end(self):
        """Check if combat should end.
        
        Returns:
            GameTerminalState.COMBAT_WIN if all enemies are dead,
            GameTerminalState.GAME_LOSE if player is dead,
            None otherwise
        """
        from engine.game_state import game_state
        
        # Revival resolves synchronously at the lethal hit. Actual death
        # takes precedence over enemy cleanup and victory hooks.
        if game_state.player.is_dead():
            return GameTerminalState.GAME_LOSE

        # Remove dead enemies first
        self._remove_dead_enemies()
        
        # Check if all enemies are dead
        if not self.enemies or all(e.is_dead() for e in self.enemies):
            for relic in game_state.player.relics:
                before_victory = getattr(relic, "on_before_victory", None)
                if before_victory is not None:
                    before_victory()
            alive_enemies = [e for e in self.enemies if e.hp > 0]
            publish_message(
                CombatEndedMessage(
                    owner=game_state.player,
                    enemies=alive_enemies,
                )
            )
            
            # Execute all queued actions before returning
            game_state.drive_actions()
            
            return GameTerminalState.COMBAT_WIN
        
        # Check if player is dead
        if game_state.player.is_dead():
            # tui_print(f"\n[COMBAT END] GAME_LOSE - Player defeated!")
            return GameTerminalState.GAME_LOSE

        return None
    
    def _init_combat(self):
        """Initialize combat state"""
        from engine.game_state import game_state
        
        # Set current combat reference
        game_state.current_combat = self
        game_state.pending_card_plays = []
        game_state.active_card_plays = []
        game_state.pending_turn_end_cards = []
        game_state.pending_turn_start_actions = []
        
        # Reset and setup combat state
        self.combat_state.reset_combat_info()
        # CombatStarted already selects the opening move. The first player
        # turn must display that choice rather than advance AI/RNG again.
        self.combat_state.preserve_enemy_intent_once = True

        if hasattr(game_state.player, "orb_manager"):
            game_state.player.orb_manager.clear_all()
            game_state.player.orb_manager.max_orb_slots = getattr(
                game_state.player,
                "base_orb_slots",
                game_state.player.orb_manager.max_orb_slots,
            )
        
        # Reset card manager for combat (initialize draw pile from deck)
        self._opening_extra_draw = 0
        if hasattr(game_state.player, 'card_manager'):
            game_state.player.card_manager.reset_for_combat()
            self._opening_extra_draw = self._prepare_opening_hand()
        
        # Reset combat flags
        self.combat_ended = False
        self.player_turn_ended = False
        self.stolen_gold = 0
        
        # Reset combat state before any opening relics or powers take effect.
        game_state.player.block = 0
        game_state.player.status_manager.status = StatusType.NEUTRAL
        game_state.player.powers = []
        game_state.player.energy = game_state.player.max_energy
        
        alive_enemies = [e for e in self.enemies if e.hp > 0]
        publish_message(CombatPreDrawMessage(
            owner=game_state.player, enemies=alive_enemies, floor=game_state.current_floor,
        ))
        from actions.card import DrawCardsAction
        # Initial draws precede normal battle-start relic actions.
        game_state.action_queue.add_action(DrawCardsAction(count=game_state.player.draw_count))
        self._opening_draw_queued = True
        publish_message(
            CombatStartedMessage(
                owner=game_state.player,
                enemies=alive_enemies,
                floor=game_state.current_floor,
            )
        )
        
        # God mode: set all enemies to 1 HP if enabled
        god_mode_enabled = game_state.config.get("debug.god_mode", False)
        if god_mode_enabled:
            for enemy in self.enemies:
                enemy.max_hp = 1
                enemy.hp = 1
            game_state.player.max_hp = 10000
            game_state.player.hp = 10000
        
    def _prepare_opening_hand(self):
        """Place innate/bottled combat copies on top; return excess draw count."""
        from engine.game_state import game_state

        card_manager = game_state.player.card_manager
        draw_pile = card_manager.get_pile("draw_pile")
        selected = {id(card) for relic in game_state.player.relics
                    if (card := getattr(relic, "selected_card", None)) is not None}
        ordinary, on_top = [], []
        for card in draw_pile:
            if (getattr(card, "innate", False) or getattr(card, "bottled", False)
                    or id(getattr(card, "origin_card", card)) in selected):
                on_top.append(card)
            else:
                ordinary.append(card)
        # Both groups preserve their post-shuffle iteration order. The end of
        # the list is the top, matching CardGroup.addToTop / draw_one.pop().
        draw_pile[:] = ordinary + on_top
        hand_size = game_state.player.draw_count + sum(
            getattr(relic, "opening_hand_size_bonus", 0) for relic in game_state.player.relics
        )
        return max(0, len(on_top) - hand_size)

    def _start_player_turn(self):
        """Start player turn - draw cards, reset energy, trigger start-of-turn effects"""
        self.player_turn_ended = False
        self.combat_state.reset_turn_info()
        from engine.game_state import game_state
        from localization import t
        from actions.watcher import ChangeStanceAction
        
        # Print player turn header
        tui_print(f"\n{t('ui.player_turn', default='=== Player Turn ===')}")

        for pile_name in ("hand", "draw_pile", "discard_pile", "exhaust_pile"):
            for card in list(game_state.player.card_manager.get_pile(pile_name)):
                if hasattr(card, "retain_this_turn"):
                    setattr(card, "retain_this_turn", False)
                if hasattr(card, "cost_until_end_of_turn"):
                    setattr(card, "cost_until_end_of_turn", None)

        # Draw cards
        draw_count = game_state.player.draw_count  # modified by relics/powers
        
        # Check for DrawReductionPower - reduce draw count
        draw_reduction = 0
        for power in game_state.player.powers:
            if hasattr(power, 'get_draw_reduction'):
                draw_reduction += power.get_draw_reduction()
        
        draw_count = max(0, draw_count - draw_reduction)

        # The normal opening draw was queued before battle-start bonuses.
        # Never deduct generated cards or bonus draws from the base amount.
        if self.combat_state.combat_turn == 0 and self._opening_draw_queued:
            draw_count = 0

        if self.combat_state.combat_turn != 0 or not self._opening_draw_queued:
            game_state.player.energy = game_state.player.max_energy

        if game_state.player.status_manager.status == StatusType.DIVINITY:
            ChangeStanceAction(StatusType.NEUTRAL).execute()

        # Half-dead enemies still need to select their revival intention.
        # Attack target selection separately excludes creatures with zero HP.
        turn_enemies = [e for e in self.enemies if not e.is_dead()]
        publish_message(
            PlayerTurnStartedMessage(
                owner=game_state.player,
                enemies=turn_enemies,
            )
        )

        if self.combat_state.combat_turn != 0:
            has_barricade = any(p.name == "Barricade" for p in game_state.player.powers)
            blur = game_state.player.get_power("Blur")
            has_blur = blur is not None and blur.duration > 0
            has_calipers = any(
                getattr(r, "idstr", None) == "Calipers" for r in game_state.player.relics
            )
            if has_barricade or has_blur:
                pass
            elif has_calipers:
                game_state.player.block = max(0, game_state.player.block - 15)
            else:
                game_state.player.block = 0
            if has_blur and blur is not None and blur.tick():
                game_state.player.remove_power(blur)

        if draw_count > 0:
            tui_print(f"\n{t('combat.draw_cards', count=draw_count, default=f'Draw {draw_count} cards')}")
            from actions.card import DrawCardsAction
            game_state.action_queue.add_action(DrawCardsAction(count=draw_count))

        from actions.base import LambdaAction

        def _publish_post_draw():
            still_alive = [enemy for enemy in self.enemies if enemy.hp > 0]
            publish_message(
                PlayerTurnPostDrawMessage(
                    owner=game_state.player,
                    enemies=still_alive,
                )
            )

        game_state.action_queue.add_action(LambdaAction(_publish_post_draw))

        if self._opening_extra_draw > 0:
            from actions.card import DrawCardsAction
            game_state.pending_turn_start_actions.append(DrawCardsAction(count=self._opening_extra_draw))
            self._opening_extra_draw = 0

        # Increment turn counter
        self.combat_state.combat_turn += 1
        self.combat_state.current_phase = "player_action"
        if getattr(self.combat_state, "preserve_enemy_intent_once", False):
            self.combat_state.preserve_enemy_intent_once = False

