"""
Miscellaneous actions (room, shop, treasure).
"""
from engine.random_streams import StreamRandom, get_rng
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from typing import Optional, TYPE_CHECKING, cast
from actions.base import Action, LambdaAction
from actions.card import AddCardAction
from actions.display import InputRequestAction
from actions.reward import AddRelicAction, AddGoldAction, AddRandomPotionAction, AddRelicByNameAction
from localization import LocalStr, t
from utils.option import Option
from utils.random import get_random_relic
from utils.registry import register
from utils.result_types import GameTerminalState
from tui.print_utils import tui_print
from utils.compatible_random import float32, java_round_float
from utils.types import CardType

if TYPE_CHECKING:
    from relics.global_relics.uncommon import BottledRelic


# ============================================================================
# Helper Functions
# ============================================================================

def _has_relic(relic_key: str, game_state=None) -> bool:
    """Check if player has a specific relic"""
    if not game_state:
        return False
    if not game_state.player:
        return False

    target = relic_key.strip().lower().replace(" ", "").replace("_", "").replace("-", "")

    for relic in game_state.player.relics:
        relic_id = getattr(relic, "idstr", None)
        if relic_id and relic_id.strip().lower().replace(" ", "").replace("_", "").replace("-", "") == target:
            return True
        relic_name = getattr(relic, "name", None)
        if relic_name and relic_name.strip().lower().replace(" ", "").replace("_", "").replace("-", "") == target:
            return True

    return False


# ============================================================================
# Room Actions
# ============================================================================

@register("action")
class LeaveRoomAction(Action):
    """Leave a room and return to map state

    Required:
        None

    Optional:
        room: The room to leave (optional, uses current_room if not specified)
    """
    def __init__(self, room=None):
        self.room = room

    def execute(self) -> None:
        """Leave a room and return to map state"""
        from engine.game_state import game_state

        # Mark room should leave flag
        target_room = self.room if self.room else game_state.current_room
        if target_room:
            target_room.should_leave = True

    
@register("action")
class EscapeAction(Action):
    """Escape from combat and return to map state

    Required:
        None

    Optional:
        None
    """
    def __init__(self):
        pass

    def execute(self) -> None:
        """Escape from combat and return to map state"""
        from engine.game_state import game_state

        set_terminal_state(GameTerminalState.COMBAT_ESCAPE)

# ============================================================================
# Shop Actions
# ============================================================================

@register("action")
class BuyItemAction(Action):
    """Action to buy an item from shop"""

    def __init__(self, shop_item, item_idx):
        self.shop_item = shop_item
        self.item_idx = item_idx

    def execute(self) -> None:
        from actions.reward import AddPotionAction
        from engine.game_state import game_state

        player = game_state.player
        if player is None or self.shop_item.purchased:
            return
        room = game_state.current_room
        prepare_prices = getattr(room, "prepare_prices", None)
        if callable(prepare_prices):
            prepare_prices()

        kind = self.shop_item.item_type
        if kind == "card_removal":
            self._request_removal(room)
            return

        price = self.shop_item.get_final_price_with_modifiers(game_state.ascension, game_state)
        if player.gold < price:
            self._show_follow_up()
            return

        if kind == "potion":
            AddPotionAction(
                self.shop_item.item, on_obtain=LambdaAction(self._pay_for_potion, (price,))
            ).execute()
            add_action(LambdaAction(self._show_follow_up))
            return

        player.gold -= price
        if kind == "card":
            AddCardAction(card=self.shop_item.item, dest_pile="deck", source="shop").execute()
        elif kind == "relic":
            AddRelicByNameAction(relic_id=self.shop_item.item.idstr).execute()
            on_relic_purchased = getattr(room, "on_shop_relic_purchased", None)
            if callable(on_relic_purchased):
                on_relic_purchased(self.shop_item.item.idstr)
        self._finish_item_purchase(price)
        self._show_follow_up()

    def _request_removal(self, room) -> None:
        from engine.card_pools import purgeable_deck_cards
        from engine.game_state import game_state

        quote = getattr(room, "actual_card_removal_price", None)
        price = self.shop_item.base_price if quote is None else quote
        player = game_state.player
        if player is None or room is None or room.card_removal_used or player.gold < price:
            self._show_follow_up()
            return
        options = [
            Option(card.info(), [LambdaAction(self._confirm_removal, (room, card, price))])
            for card in purgeable_deck_cards(player, exclude_bottled=True)
        ]
        if not options:
            self._show_follow_up()
            return
        options.append(Option(LocalStr("ui.cancel"), actions=[]))
        add_actions([
            InputRequestAction(
                title=LocalStr("ui.choose_cards_to_remove"),
                options=options,
                must_select=False,
            ),
            LambdaAction(self._show_follow_up),
        ], to_front=True)

    def _confirm_removal(self, room, card, price: int) -> None:
        from actions.card_lifecycle import RemoveCardAction
        from engine.card_pools import purgeable_deck_cards
        from engine.game_state import game_state

        player = game_state.player
        if (
            player is None or game_state.current_room is not room or room.card_removal_used
            or player.gold < price
            or card not in purgeable_deck_cards(player, exclude_bottled=True)
        ):
            return
        RemoveCardAction(card, "deck").execute()
        if card in player.deck:
            return

        player.gold -= price
        room.card_removal_used = True
        room.card_removal_price = game_state.card_removal_price + 25
        game_state.card_removal_price = room.card_removal_price
        update_price = getattr(room, "update_removal_price", None)
        if callable(update_price):
            update_price(after_removal=True)
        self._record_shop_spend(price)
        tui_print(t("ui.shop_removed_card", default="Removed a card from deck"))

    def _pay_for_potion(self, price: int) -> None:
        from engine.game_state import game_state

        game_state.player.gold -= price
        self._finish_item_purchase(price)

    def _finish_item_purchase(self, price: int) -> None:
        from engine.game_state import game_state

        self.shop_item.purchased = True
        # Capture the bought item before the Courier can replace it in this slot.
        item = self.shop_item.item
        if _has_relic("TheCourier", game_state):
            for relic in game_state.player.relics:
                hook = getattr(relic, "should_restock_shop_item", None)
                if hook:
                    if hook(self.shop_item.item_type, self.shop_item.item):
                        self._restock_shop_item(game_state)
                    break
            else:
                self._restock_shop_item(game_state)

        item_name = getattr(item, "display_name", None)
        if item_name is None:
            item_name = getattr(item, "name", "Unknown Item")
        tui_print(t("ui.shop_bought_item", default=f"Bought {item_name} for {price} gold!"))
        self._record_shop_spend(price)

    def _record_shop_spend(self, price: int) -> None:
        from engine.game_state import game_state

        if _has_relic("MawBank", game_state):
            game_state.gold_spent_in_shop = getattr(game_state, "gold_spent_in_shop", 0) + price

    def _show_follow_up(self) -> None:
        from engine.game_state import game_state
        from engine.runtime_events import RuntimeEvent, emit_runtime_event

        menu = self._build_follow_up_menu(game_state)
        if menu:
            emit_runtime_event(RuntimeEvent(kind="shop_updated", data={"room": game_state.current_room}))
            add_action(menu)

    def _build_follow_up_menu(self, game_state):
        room = getattr(game_state, "current_room", None)
        if room is None or getattr(room, "should_leave", False):
            return None
        build_menu = getattr(room, "_build_shop_menu", None)
        if build_menu is None:
            return None
        return build_menu()

    def _restock_shop_item(self, game_state) -> None:
        """Replace purchased shop slot with a new generated item."""
        from rooms.shop_state import restock_shop_item

        player = getattr(game_state, "player", None)
        if not player:
            return

        restock_shop_item(self.shop_item, player)


# ============================================================================
# Treasure Actions
# ============================================================================

def _chest_gold(base_gold: int) -> int:
    lower = float32(base_gold * float32(0.9))
    upper = float32(base_gold * float32(1.1))
    value = cast(StreamRandom, get_rng("treasure")).random_float(lower, upper)
    return java_round_float(value)


@register("action")
class OpenChestAction(Action):
    """Action to open a treasure chest"""

    def __init__(self, treasure_room):
        self.treasure_room = treasure_room

    def execute(self) -> None:
        from engine.game_state import game_state
        from actions.room_rewards import ChooseRoomRewardsAction
        from relics.global_relics.special import BlueKey
        if self.treasure_room.chest_opened:
            return

        self.treasure_room.init()
        self.treasure_room.chest_opened = True
        chest_open_actions = self.treasure_room.get_chest_open_actions()
        # Handle chest contents based on type
        if self.treasure_room.chest_type == "boss":
            from actions.reward import ChooseBossRelicAction

            add_actions([*chest_open_actions, ChooseBossRelicAction(room=self.treasure_room)])
            return

        rewards: list[Action] = [action for action in chest_open_actions if isinstance(action, AddRelicAction)]
        effects = [action for action in chest_open_actions if not isinstance(action, AddRelicAction)]
        linked = None
        base_gold, rarity = self.treasure_room.chest_reward
        if base_gold:
            rewards.append(AddGoldAction(amount=_chest_gold(base_gold), source="treasure"))
        relic = get_random_relic(rarities=[rarity])
        if relic:
            relic_reward = AddRelicAction(relic)
            rewards.append(relic_reward)
            if not game_state.has_key(BlueKey):
                key_reward = AddRelicAction(BlueKey())
                rewards.append(key_reward)
                linked = (relic_reward, key_reward)

        for held_relic in game_state.player.relics:
            remove_reward = getattr(held_relic, "should_remove_chest_relic", None)
            if remove_reward is not None and remove_reward():
                first_relic = next((reward for reward in rewards if isinstance(reward, AddRelicAction)), None)
                if first_relic is not None:
                    if linked is not None and first_relic is linked[0]:
                        rewards.remove(linked[1])
                        linked = None
                    rewards.remove(first_relic)
                break

        add_actions(
            [*effects, ChooseRoomRewardsAction(self.treasure_room, rewards, linked=linked)],
            to_front=True,
        )


@register("action")
class SkipToBossAction(Action):
    """Skip to the boss floor.
    
    Required:
        None
        
    Optional:
        None
    """
    def execute(self) -> None:
        """Skip to boss floor."""
        from engine.game_state import game_state
        
        # Set flag to skip to boss
        game_state.skip_to_boss = True
        tui_print(t("ui.event_skip_to_boss", default="[Event] Skipping to boss!"))

@register("action")
class BottledCardInputRequestAction(Action):
    """Present permanent deck instances of the relic's card type."""

    def __init__(self, relic: "BottledRelic", card_type: CardType):
        self.relic = relic
        self.card_type = card_type

    def execute(self) -> None:
        from engine.card_pools import definitions, original_id
        from engine.game_state import game_state

        player = game_state.player
        if player is None or self.relic not in player.relics or self.relic.selected_card is not None:
            return

        records = definitions()
        protected = {"Necronomicurse", "CurseOfTheBell", "AscendersBane"}
        options = []
        for card in player.deck:
            card_id = original_id(card)
            record = records.get(card_id)
            card_type = CardType[record.type] if record else card.card_type
            if card_type == self.card_type and card_id not in protected:
                options.append(Option(card.info(), [LambdaAction(self.relic.bind_card, args=(card,))]))

        if options:
            add_action(InputRequestAction(
                title=LocalStr("ui.choose_card_to_bottle", default="Choose a card to bottle"),
                options=options,
            ), to_front=True)
