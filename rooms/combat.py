"""
Combat room implementation - manages Combat instance execution.
"""
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions, request_input, set_terminal_state
from typing import List, cast

from actions.base import Action
from actions.display import DisplayTextAction
from actions.reward import AddEliteRelicAction, AddGoldAction, AddPotionAction, AddRandomPotionAction, AddRelicAction
from actions.room_rewards import ChooseRoomRewardsAction
from actions.card import ChooseAddRandomCardAction, ChooseObtainCardAction
from actions.card_choice import ShowCardRewardAction
from actions.misc import LeaveRoomAction
from engine.card_rewards import card_reward_count
from utils.result_types import GameTerminalState
from engine.combat import Combat
from rooms.base import Room
from utils.registry import register
from utils.types import RoomType, RarityType, CombatType

@register("room")
class CombatRoom(Room):
    """Combat room - manages the creation and execution of Combat"""

    def __init__(self, enemies=None, room_type=RoomType.MONSTER, encounter_name: str = "", **kwargs):
        super().__init__(**kwargs)
        self.room_type = room_type
        self.enemies = enemies or []
        self.encounter_name = encounter_name  # Track encounter name for history
        self.combat = None
    
    def init(self):
        """Initialize the combat instance"""
        from engine.game_state import game_state

        if self.room_type == RoomType.BOSS and not self.enemies:
            raise ValueError("Boss room requires a nonempty encounter")

        if (
            self.room_type == RoomType.ELITE
            and game_state.player is not None
        ):
            for relic in game_state.player.relics:
                if getattr(relic, "idstr", None) == "PreservedInsect":
                    hook = getattr(relic, "apply_elite_hp_reduction", None)
                    if hook is not None:
                        hook(self.enemies)
                    break

        # Determine combat type based on room type
        combat_type = CombatType.BOSS if self.room_type == RoomType.BOSS else CombatType.ELITE if self.room_type == RoomType.ELITE else CombatType.NORMAL
        
        self.combat = Combat(
            enemies=self.enemies,
            combat_type=combat_type
        )
    
    def enter(self):
        """Enter combat room and execute combat"""
        from engine.game_state import game_state
        actions = []

        # Display room entry message
        if self.room_type == RoomType.BOSS:
            actions.append(DisplayTextAction(text_key="rooms.combat.boss_enter"))
        elif self.room_type == RoomType.ELITE:
            actions.append(DisplayTextAction(text_key="rooms.combat.elite_enter"))
        else:
            actions.append(DisplayTextAction(text_key="rooms.combat.enter"))

        # Execute combat
        assert self.combat is not None
        result = self.combat.start()
        
        # Handle combat result
        if result == GameTerminalState.COMBAT_WIN:
            victory_actions = self._handle_victory()
            if victory_actions:
                actions.extend(victory_actions)
        elif result == GameTerminalState.COMBAT_ESCAPE:
            actions.append(LeaveRoomAction(room=self))
        # ESCAPE：没有reward
        
        if result in (GameTerminalState.GAME_LOSE, GameTerminalState.GAME_EXIT):
            return result
        if actions:
            add_actions(actions)
        return None
    
    def leave(self):
        """Leave the combat room"""
        super().leave()
        # Clean up combat state
        if self.combat:
            self.combat = None
    
    def _handle_victory(self) -> List['Action']:
        """Handle combat victory - add rewards"""
        from engine.game_state import game_state
        from engine.messages import EliteVictoryMessage
        from actions.misc import _has_relic
        actions = []
        
        # Display victory message
        actions.append(DisplayTextAction(text_key="rooms.combat.victory"))

        # Increment normal encounter counter and track history (only for normal monsters, not elites/bosses)
        if self.room_type == RoomType.MONSTER:
            game_state.normal_encounters_fought += 1
            if self.encounter_name:
                game_state.encounter_history.append(self.encounter_name)

        # Track elite history
        if self.room_type == RoomType.ELITE:
            if self.encounter_name:
                game_state.elite_history.append(self.encounter_name)

        # Act 3/4 boss combats should not grant combat rewards.
        if (
            self.room_type == RoomType.BOSS
            and game_state.current_act in (3, 4)
        ):
            actions.append(LeaveRoomAction(room=self))
            return actions

        combat = self.combat
        assert combat is not None

        rewards: list[Action] = []
        gold_amount = self._calculate_gold_reward()
        if gold_amount > 0:
            rewards.append(AddGoldAction(amount=gold_amount, source="combat"))

        if self.room_type == RoomType.ELITE:
            followups: list[Action] = [AddEliteRelicAction()]
            game_state.publish_message(
                EliteVictoryMessage(
                    owner=game_state.player,
                    room=self,
                    encounter_name=self.encounter_name,
                    entities=[],
                ),
                followups=followups,
            )
            for followup in followups:
                if isinstance(followup, AddEliteRelicAction):
                    relic = cast(AddEliteRelicAction, followup).draw()
                    if relic is not None:
                        rewards.append(AddRelicAction(relic))
                else:
                    actions.append(followup)

        chance = 100 if _has_relic("White Beast Statue", game_state) else game_state.potion_drop_chance
        potion_reward = None
        if get_rng("potion").randint(0, 99) < chance:
            potion_reward = AddRandomPotionAction(character=game_state.player.character)
            game_state.potion_drop_chance -= 10
        else:
            game_state.potion_drop_chance += 10

        if self.room_type == RoomType.BOSS:
            actions.extend(rewards)
            actions.append(ChooseAddRandomCardAction(pile="deck", total=3, namespace=game_state.player.namespace,
                                                      rarity=RarityType.RARE))
            if potion_reward is not None:
                actions.append(potion_reward)
            actions.append(LeaveRoomAction(room=self))
            return actions

        if potion_reward is not None:
            potion = potion_reward.draw()
            if potion is not None:
                rewards.append(AddPotionAction(potion, allow_replace=False))

        encounter_type = "normal" if combat.combat_type == CombatType.NORMAL else "elite"
        reward_amount = 1
        for relic in game_state.player.relics:
            amount_hook = getattr(relic, "modify_card_reward_amount", None)
            if amount_hook is not None:
                reward_amount = amount_hook(reward_amount, encounter_type)
        reward_options = card_reward_count(encounter_type)
        for _ in range(reward_amount):
            candidates = ChooseObtainCardAction(
                total=reward_options,
                namespace=game_state.player.namespace,
                encounter_type=encounter_type,
                use_rolling_offset=True,
                allow_upgraded=True,
            ).generate_candidates()
            if candidates:
                rewards.append(ShowCardRewardAction(candidates, "deck", can_skip=True, allow_singing_bowl=True))

        actions.append(ChooseRoomRewardsAction(self, rewards))
        return actions
    
    def _calculate_gold_reward(self) -> int:
        """
        Calculate gold reward based on enemy difficulty.
        
        Returns:
            Gold amount to award
        
        Normal enemy gold with random fluctuation: 10-20
        Elite enemy gold with random fluctuation: 25-35
        Boss gold with random fluctuation: 95-105
        """

        if self.room_type == RoomType.BOSS:
            from engine.game_state import game_state
            from utils.compatible_random import float32, java_round_float

            amount = get_rng("misc").randint(95, 105)
            if game_state.ascension >= 13:
                return java_round_float(float32(amount * 0.75))
            return amount
        elif self.room_type == RoomType.ELITE:
            return get_rng("treasure").randint(25, 35)
        else:
            return get_rng("treasure").randint(10, 20)
