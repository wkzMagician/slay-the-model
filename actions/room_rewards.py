"""Claim fixed rewards or leave those that are still available."""

from typing import cast

from actions.base import Action
from actions.card_choice import ShowCardRewardAction
from actions.display import InputRequestAction
from actions.reward import AddGoldAction, AddPotionAction, AddRelicAction, LosePotionAction
from engine.runtime_api import add_action
from localization import LocalStr
from utils.option import Option
from utils.registry import register


@register("action")
class ClaimRoomRewardAction(Action):
    def __init__(self, claim: Action, remaining: "ChooseRoomRewardsAction"):
        self.claim = claim
        self.remaining = remaining

    def execute(self) -> None:
        self.claim.execute()
        add_action(self.remaining)


@register("action")
class ChooseRoomRewardsAction(Action):
    def __init__(self, room, rewards: list[Action], *, linked: tuple[Action, Action] | None = None):
        self.room = room
        self.rewards = rewards
        self.linked = linked

    def execute(self) -> None:
        from actions.misc import LeaveRoomAction
        from engine.game_state import game_state

        player = game_state.player
        if not self.rewards:
            add_action(LeaveRoomAction(room=self.room))
            return

        full = len(player.potions) >= player.potion_limit
        has_sozu = any(getattr(relic, "idstr", None) == "Sozu" for relic in player.relics)
        blocked_potion = False
        options = []
        linked = getattr(self, "linked", None)
        for index, reward in enumerate(self.rewards):
            enabled = True
            if isinstance(reward, AddGoldAction):
                name = LocalStr("ui.room_reward_gold", amount=cast(AddGoldAction, reward).amount)
            elif isinstance(reward, AddRelicAction):
                name = cast(AddRelicAction, reward).relic.local("name")
            elif isinstance(reward, AddPotionAction):
                name = cast(AddPotionAction, reward).potion.local("name")
                enabled = not full or has_sozu
                blocked_potion |= not enabled
            elif isinstance(reward, ShowCardRewardAction):
                name = LocalStr("ui.room_reward_card")
            else:
                raise TypeError(f"Unsupported room reward: {type(reward).__name__}")
            if linked is not None and reward in linked:
                remaining = ChooseRoomRewardsAction(self.room, [item for item in self.rewards if item not in linked])
            else:
                remaining = ChooseRoomRewardsAction(
                    self.room, self.rewards[:index] + self.rewards[index + 1:], linked=linked,
                )
            options.append(Option(
                name, [ClaimRoomRewardAction(reward, remaining)], enabled=enabled,
                disabled_reason=LocalStr("ui.potion_reward_no_slot") if not enabled else None,
            ))

        options.append(Option(LocalStr("ui.leave_room_rewards"), [LeaveRoomAction(room=self.room)]))
        if blocked_potion:
            for index, potion in enumerate(player.potions):
                options.append(Option(
                    LocalStr("ui.discard_potion_reward_slot", name=potion.local("name")),
                    [ClaimRoomRewardAction(LosePotionAction(index=index), self)],
                ))
        add_action(InputRequestAction(title=LocalStr("ui.room_rewards_title"), options=options))
