"""
Rest room implementation.
"""
from typing import cast

from engine.runtime_api import add_action, add_actions
from actions.base import Action, LambdaAction
from engine.card_pools import purgeable_deck_cards
from engine.card_rewards import card_reward_count
from actions.card import (
    ChooseObtainCardAction,
    ChooseRemoveCardAction,
    ChooseUpgradeCardAction,
)
from actions.display import InputRequestAction, DisplayTextAction
from actions.reward import AddRelicAction
from actions.room_rewards import ChooseRoomRewardsAction
from actions.misc import LeaveRoomAction, _has_relic
from engine.game_state import game_state
from relics.global_relics.rare import Girya
from relics.global_relics.special import RedKey
from rooms.base import Room
from utils.compatible_random import float32
from utils.option import Option
from utils.registry import register
from utils.random import get_random_relic
from utils.types import RoomType
from actions.combat import HealAction

@register("room")
class RestRoom(Room):
    """Rest site room where player can rest, upgrade cards, or recall Ruby Key"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.room_type = RoomType.REST
        self.localization_prefix = "rooms"
    
    def init(self):
        """Initialize the rest room"""
        pass
    
    def enter(self) -> None:
        """Enter rest room and return the initial rest actions."""
        actions = []
        for relic in game_state.player.relics:
            on_enter_rest_room = getattr(relic, "on_enter_rest_room", None)
            if callable(on_enter_rest_room):
                on_enter_rest_room()
                continue
            on_enter_rest_room_legacy = getattr(relic, "onEnterRestRoom", None)
            if callable(on_enter_rest_room_legacy):
                on_enter_rest_room_legacy()

        if _has_relic("EternalFeather", game_state):
            deck = game_state.player.card_manager.get_pile('deck')
            deck_size = len(deck)
            heal_amount = (deck_size // 5) * 3
            if heal_amount > 0:
                actions.append(HealAction(amount=heal_amount))

        actions.append(DisplayTextAction(text_key="rooms.RestRoom.enter"))
        actions.append(LambdaAction(self._return_to_campfire))
        add_actions(actions)
    
    def leave(self):
        """Leave the rest room"""
        super().leave()
        # Handle Ancient Tea Set - add energy next turn
        if _has_relic("AncientTeaSet", game_state):
            # set relic available for next combat
            for relic in game_state.player.relics:
                if getattr(relic, "idstr", "").lower() == "ancientteaset":
                    setattr(relic, "is_rest_last_room", True)
                    break
    
    def _rest_heal_amount(self) -> int:
        player = game_state.player
        heal_amount = int(float32(float32(player.max_hp) * float32(0.3)))
        for relic in player.relics:
            modify_rest_heal = getattr(relic, "modify_rest_heal", None)
            if modify_rest_heal is not None:
                heal_amount = modify_rest_heal(heal_amount)
        return heal_amount

    def _build_rest_menu(self) -> InputRequestAction:
        return InputRequestAction(title=self.local("title"), options=self._create_options())

    def _return_to_campfire(self) -> None:
        menu = self._build_rest_menu()
        add_action(menu if menu.options else LeaveRoomAction(room=self), to_front=True)

    def _dig(self) -> None:
        relic = get_random_relic()
        rewards = [AddRelicAction(relic)] if relic is not None else []
        add_action(ChooseRoomRewardsAction(self, rewards), to_front=True)

    def _create_options(self) -> list[Option]:
        player = game_state.player
        options = []
        leave = LeaveRoomAction(room=self)
        return_to_menu = LambdaAction(self._return_to_campfire)

        if not self._check_relic("CoffeeDripper"):
            rest_actions: list[Action] = [HealAction(amount=self._rest_heal_amount())]
            if self._check_relic("DreamCatcher"):
                rest_actions.append(ChooseObtainCardAction(
                    total=card_reward_count(),
                    namespace=player.namespace,
                    use_rolling_offset=True,
                    allow_upgraded=True,
                ))
            options.append(Option(self.local("rest"), [*rest_actions, leave]))

        deck = player.card_manager.get_pile("deck")
        if not self._check_relic("FusionHammer") and any(card.can_upgrade() for card in deck):
            options.append(Option(self.local("smith"), [ChooseUpgradeCardAction(
                pile="deck", on_confirm=leave, on_cancel=return_to_menu,
            )]))

        if not game_state.has_key(RedKey):
            options.append(Option(self.local("recall"), [AddRelicAction(RedKey()), leave]))

        girya = next((cast(Girya, relic) for relic in player.relics if isinstance(relic, Girya)), None)
        if girya is not None and girya.can_use_at_rest():
            options.append(Option(self.local("lift"), [LambdaAction(girya.on_trigger), leave]))

        if self._check_relic("PeacePipe") and purgeable_deck_cards(player, exclude_bottled=True):
            options.append(Option(self.local("toke"), [ChooseRemoveCardAction(
                pile="deck", purgeable_only=True, exclude_bottled=True,
                on_confirm=leave, on_cancel=return_to_menu,
            )]))

        if self._check_relic("Shovel"):
            options.append(Option(self.local("dig"), [LambdaAction(self._dig)]))
        return options

    def _check_relic(self, relic_name: str) -> bool:
        return _has_relic(relic_name, game_state)
