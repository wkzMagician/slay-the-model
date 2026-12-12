from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from collections.abc import Callable
from typing import TYPE_CHECKING, List

from actions.base import Action
from actions.combat_cards import AttackAction, PlayCardAction, PlayCardBHAction
from actions.combat_damage import DealDamageAction, GainBlockAction, HealAction, LoseHPAction
from actions.combat_status import ApplyPowerAction, RemovePowerAction, UsePotionAction, UsePotionBHAction
from entities.creature import Creature
from localization import t
from engine.runtime_events import emit_text as print
from utils.registry import register
from utils.result_types import GameTerminalState
from utils.types import CombatType

if TYPE_CHECKING:
    from enemies.base import Enemy


@register("action")
class ModifyMaxHpAction(Action):
    """Modify player's max HP."""

    def __init__(self, amount: int):
        self.amount = amount

    def execute(self) -> None:
        from engine.game_state import game_state

        if game_state.player:
            player = game_state.player
            old_max_hp = player.max_hp
            player.max_hp += self.amount
            gained = player.max_hp - old_max_hp
            if gained > 0:
                HealAction(amount=gained, target=player).execute()
            print(t("ui.max_hp_changed", default=f"Max HP changed by {self.amount}!", amount=self.amount))


@register("action")
class RemoveEnemyAction(Action):
    """Remove an enemy from combat."""

    def __init__(self, enemy: "Enemy"):
        self.enemy = enemy

    def execute(self) -> None:
        from engine.game_state import game_state

        if game_state.current_combat:
            game_state.current_combat.remove_enemy(self.enemy)


@register("action")
class AddEnemyAction(Action):
    """Add an enemy to combat."""

    def __init__(self, enemy: "Enemy | type[Enemy]", *, position: int | None = None):
        self.enemy = enemy
        self.position = position

    def execute(self) -> None:
        from enemies.base import Enemy
        from engine.game_state import game_state

        combat = game_state.current_combat
        if combat:
            enemy = self.enemy() if isinstance(self.enemy, type) else self.enemy
            if isinstance(enemy, Enemy) and enemy not in combat.enemies:
                if self.position is not None:
                    enemy.formation_position = self.position
                combat.add_enemy(enemy)
                notify_enemy_spawned(enemy)
                if enemy in combat.enemies and not enemy.is_dead():
                    enemy.initialize_spawn_intention(game_state.current_floor)


def notify_enemy_spawned(enemy: "Enemy") -> None:
    """Notify the player's relics about a summon or a returning enemy."""
    from engine.game_state import game_state

    player = game_state.player
    if player is not None:
        for relic in list(player.relics):
            hook = getattr(relic, "on_spawn_monster", None)
            if callable(hook):
                hook(enemy, player)


class RollEnemyIntentionAction(Action):
    """Resolve an intent roll already queued by an enemy's move."""

    def __init__(self, enemy: "Enemy"):
        self.enemy = enemy

    def execute(self) -> None:
        from engine.game_state import game_state

        combat = game_state.current_combat
        if combat is not None and not combat.combat_ended and any(
            not enemy.is_dead() for enemy in combat.enemies
        ):
            self.enemy.advance_intention_after_turn(game_state.current_floor)


@register("action")
class GainEnergyAction(Action):
    """Gain energy for the player."""

    def __init__(self, energy: int | Callable[[], int]):
        self.energy = energy

    def execute(self) -> None:
        from engine.game_state import game_state

        if game_state.player:
            energy_amount = self.energy() if callable(self.energy) else self.energy
            energy_amount = int(energy_amount)
            game_state.player.gain_energy(energy_amount)
            if energy_amount != 0:
                print(t("combat.gain_energy").format(amount=energy_amount))


@register("action")
class EndTurnAction(Action):
    """End the player's turn."""

    def execute(self) -> None:
        from engine.game_state import game_state

        if game_state.current_combat is None:
            return
        game_state.current_combat.player_turn_ended = True
        game_state.current_combat.combat_state.current_phase = "player_end"
        from actions.card_play_lifecycle import cancel_pending_card_plays
        cancel_pending_card_plays()
        print(t("combat.end_turn"))


@register("action")
class TriggerRelicAction(Action):
    """Trigger a relic's passive or active effect."""

    def __init__(self, relic_name: str):
        self.relic_name = relic_name

    def execute(self) -> None:
        from engine.game_state import game_state
        from utils.registry import get_registered

        if not game_state.player:
            return

        relic = get_registered("relic", self.relic_name)
        if not relic:
            return

        if hasattr(relic, "on_trigger"):
            relic.on_trigger()
        elif hasattr(relic, "passive"):
            relic.passive()


@register("action")
class StartFightAction(Action):
    """Start a fight and run its event-specific follow-up actions.

    The optional reward count enables the standard potion roll and counts the
    event's reward entries before potion and card rewards are generated.
    """

    def __init__(
        self,
        enemies: List["Enemy"],
        combat_type: CombatType = CombatType.NORMAL,
        victory_actions: List[Action] | None = None,
        escape_actions: List[Action] | None = None,
        *,
        pre_potion_reward_count: int | None = None,
        show_potion_reward: bool = True,
        elite_trigger: bool = False,
        victory_rewards: list[Action] | None = None,
        finish_rewards: Action | None = None,
    ):
        self.enemies = enemies
        self.combat_type = combat_type
        self.victory_actions = victory_actions or []
        self.escape_actions = escape_actions or []
        self.pre_potion_reward_count = pre_potion_reward_count
        self.show_potion_reward = show_potion_reward
        self.elite_trigger = elite_trigger
        self.victory_rewards = victory_rewards
        self.finish_rewards = finish_rewards

    def execute(self) -> None:
        from actions.reward import AddPotionAction, ChoosePotionRewardsAction, roll_combat_potion_reward
        from engine.combat import Combat

        if not self.enemies:
            return

        combat = Combat(enemies=self.enemies, combat_type=self.combat_type)
        combat.event_elite_trigger = getattr(self, "elite_trigger", False)
        result = combat.start()

        if result == GameTerminalState.COMBAT_WIN:
            reward_count = getattr(self, "pre_potion_reward_count", None)
            potion = roll_combat_potion_reward(reward_count) if reward_count is not None else None
            rewards = getattr(self, "victory_rewards", None)
            if rewards is not None:
                from actions.card_choice import EventCombatCardRewardAction
                from actions.room_rewards import ChooseRoomRewardsAction
                from engine.game_state import game_state

                rewards = list(rewards)
                if potion is not None and self.show_potion_reward:
                    rewards.append(AddPotionAction(potion, allow_replace=False))
                card_reward = EventCombatCardRewardAction().prepare()
                if card_reward is not None:
                    rewards.append(card_reward)
                add_action(ChooseRoomRewardsAction(
                    game_state.current_room, rewards, on_leave=self.finish_rewards,
                ))
            elif potion is not None and self.show_potion_reward:
                add_action(ChoosePotionRewardsAction([potion]))
            add_actions(self.victory_actions)
        elif result == GameTerminalState.COMBAT_ESCAPE:
            add_actions(self.escape_actions)
        elif result in (GameTerminalState.GAME_LOSE, GameTerminalState.GAME_EXIT, GameTerminalState.GAME_ABANDONED):
            set_terminal_state(result)


@register("action")
class LoseMaxHPAction(Action):
    """Lose max HP permanently."""

    def __init__(self, amount: int):
        self.amount = amount

    def execute(self) -> None:
        from engine.game_state import game_state

        player = game_state.player
        player.max_hp -= self.amount
        player.hp = min(player.hp, player.max_hp)

        print(f"Lost {self.amount} max HP. New max HP: {player.max_hp}")

