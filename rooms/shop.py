"""Shop room orchestration."""
from engine.card_pools import purgeable_deck_cards
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from engine.runtime_events import emit_text
from rooms.base import Room
from rooms.shop_state import ShopItem, game_state_has_relic, generate_shop_items, preview_shop_card
from rooms.shop_menu import build_shop_menu
from rooms.shop_pricing import compute_card_removal_price
from utils.compatible_random import float32, java_round_float
from utils.types import RoomType


_has_relic = game_state_has_relic


class ShopRoom(Room):
    """Shop room where the player can buy cards, relics, potions, and card removal."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.room_type = RoomType.MERCHANT
        self.localization_prefix = "rooms"
        self.items = []
        self.card_removal_price = 75
        self.card_removal_used = False
        self.actual_card_removal_price = None

    def init(self):
        """Initialize the shop inventory."""
        from engine.game_state import game_state

        game_state.current_room = self
        self.card_removal_price = getattr(game_state, "card_removal_price", 75)
        self.items = self._generate_items()
        self.actual_card_removal_price = None
        self.prepare_prices()

    def enter(self) -> None:
        """Enter the shop and present the initial menu."""
        from engine.game_state import game_state
        from engine.messages import ShopEnteredMessage

        game_state.current_room = self
        emit_text(self.local("enter", default="Enter the room"))
        publish_message(
            ShopEnteredMessage(owner=game_state.player, room=self, entities=[]),
        )
        add_action(self._build_shop_menu())

    def leave(self):
        """Leave the shop and reset single-visit state."""
        from engine.game_state import game_state
        super().leave()
        if game_state.current_room is self:
            game_state.current_room = None
        self.card_removal_used = False

    def _generate_items(self):
        """Generate the current shop inventory."""
        from engine.game_state import game_state
        return generate_shop_items(player=getattr(game_state, "player", None))

    def prepare_prices(self):
        from engine.game_state import game_state
        for item in self.items:
            item.prepare_price(game_state.ascension, game_state.player)
        if self.actual_card_removal_price is None:
            self.update_removal_price()

    def update_removal_price(self, after_removal=False):
        from engine.game_state import game_state
        self.actual_card_removal_price = compute_card_removal_price(
            self.card_removal_price,
            has_membership_card=_has_relic("MembershipCard", game_state),
            has_the_courier=_has_relic("TheCourier", game_state),
            has_smiling_mask=_has_relic("SmilingMask", game_state),
            after_removal=after_removal,
        )

    def on_shop_relic_purchased(self, relic_id):
        from engine.game_state import game_state
        if relic_id == "MembershipCard":
            for item in self.items:
                item.quoted_price = java_round_float(float32(item.quoted_price * float32(0.5)))
            self.actual_card_removal_price = compute_card_removal_price(
                self.card_removal_price, has_membership_card=True,
                has_smiling_mask=_has_relic("SmilingMask", game_state),
            )
        if relic_id == "SmilingMask":
            self.actual_card_removal_price = 50
        relic = next((item for item in game_state.player.relics if getattr(item, "idstr", None) == relic_id), None)
        if relic is not None:
            for item in self.items:
                if item.item_type == "card" and not item.purchased and item.item is not None:
                    preview_shop_card(item.item, [relic])

    def _build_shop_menu(self):
        """Build the current shop menu."""
        from engine.game_state import game_state

        self.prepare_prices()
        player = getattr(game_state, "player", None)
        player_gold = getattr(player, "gold", None) if player else None

        return build_shop_menu(
            title=self.local("title"),
            localize=self.local,
            items=self.items,
            player_gold=player_gold,
            ascension_level=game_state.ascension,
            card_removal_price=self.card_removal_price,
            card_removal_used=self.card_removal_used,
            has_smiling_mask=_has_relic("SmilingMask", game_state),
            has_membership_card=_has_relic("MembershipCard", game_state),
            has_the_courier=_has_relic("TheCourier", game_state),
            room=self,
            removal_quote=self.actual_card_removal_price,
            has_removal_targets=player is not None and bool(purgeable_deck_cards(player, exclude_bottled=True)),
        )
