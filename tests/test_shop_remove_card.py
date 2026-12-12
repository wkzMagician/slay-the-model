"""Native shop menu tests for purchase confirmation and cancellation."""
from unittest.mock import Mock

import pytest

from actions.misc import BuyItemAction
from cards.ironclad.strike import Strike
from engine.card_pools import definitions
from engine.game_state import game_state
from engine.random_streams import get_rng
from potions.global_potions import BlockPotion, FirePotion
from relics.pools import make_relic
from rooms.shop import ShopRoom
from rooms.shop_state import ShopItem


def open_shop(*, relics=(), items=()):
    player = game_state.player
    player.gold = 200
    player.relics = [make_relic(key) for key in relics]
    room = ShopRoom()
    room.items = list(items)
    game_state.current_room = room
    return room


def buy(room, kind):
    menu = room._build_shop_menu()
    return next(action for option in menu.options for action in option.actions
                if isinstance(action, BuyItemAction) and action.shop_item.item_type == kind)


def test_shop_panels_refresh_before_next_choice_after_purchase_and_removal(monkeypatch):
    from tui.handlers.display_handler import DisplayHandler

    app = Mock()
    monkeypatch.setattr("tui._tui_app", app)
    item = ShopItem("card", Strike(), 50)
    room = open_shop(items=[item])
    player = game_state.player
    player.gold = 999
    player.card_manager.piles["deck"] = [Strike()]
    room.enter()
    DisplayHandler(app).display_room(room, game_state)
    balances = []
    app.update_player_info.side_effect = lambda player, gs: balances.append(player.gold)
    snapshots = []
    choices = iter(([1], [0], [0], [0]))

    def choose(request):
        snapshots.append(app.update_display_content.call_args.args[0])
        return next(choices)

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    game_state.drive_actions()
    initial, purchased, _, removed = snapshots
    assert "999" in initial and "50g" in initial
    assert "949" in purchased and "50g" not in purchased and "75g" in purchased
    assert "874" in removed and "75g" not in removed
    assert balances == [949, 874]


@pytest.mark.parametrize("relics, price", [((), 75), (("SmilingMask",), 50), (("TheCourier",), 60)])
@pytest.mark.parametrize("answer", [[], [0], [1]])
def test_removal_commits_only_after_a_card_is_chosen(monkeypatch, relics, price, answer):
    room = open_shop(relics=relics)
    player = game_state.player
    protected = definitions()["CurseOfTheBell"].make_card()
    bottled = Strike()
    bottled.bottled = True
    chosen = Strike()
    player.card_manager.piles["deck"] = [protected, bottled, chosen]
    game_state.config.auto_select = True
    action = buy(room, "card_removal")
    calls = []

    def choose(request):
        if not calls:
            assert not request.must_select
            assert len(request.options) == 2
            assert player.gold == 200
            assert game_state.card_removal_price == 75
            assert not room.card_removal_used
            calls.append(request)
            return answer
        return [len(request.options) - 1]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    game_state.add_action(action)
    game_state.drive_actions()

    purchased = answer == [0]
    assert calls
    assert player.gold == (200 - price if purchased else 200)
    assert game_state.card_removal_price == (100 if purchased else 75)
    assert room.card_removal_used is purchased
    assert list(player.deck) == ([protected, bottled] if purchased else [protected, bottled, chosen])


def test_shop_does_not_offer_removal_for_unpurgeable_deck():
    room = open_shop()
    game_state.player.card_manager.piles["deck"] = [
        definitions()[key].make_card() for key in ("Necronomicurse", "AscendersBane", "CurseOfTheBell")
    ]
    assert not any(isinstance(action, BuyItemAction) for option in room._build_shop_menu().options
                   for action in option.actions)
    assert game_state.player.gold == 200


@pytest.mark.parametrize("method", ["empty", "sozu", "skip", "replace"])
@pytest.mark.parametrize("courier", [False, True])
def test_potion_payment_and_restock_require_obtainment(monkeypatch, method, courier):
    player = game_state.player
    potion = FirePotion()
    item = ShopItem("potion", potion, 40)
    relics = ["TheCourier"] if courier else []
    if method == "sozu":
        relics.append("Sozu")
    room = open_shop(relics=relics, items=[item])
    if method in ("skip", "replace"):
        for _ in range(player.potion_limit):
            player.potions.append(BlockPotion())
    before = list(player.potions)
    action = buy(room, "potion")
    quote = item.get_final_price_with_modifiers(game_state.ascension, game_state)
    rng_before = get_rng("potion").getstate()
    merchant_before = get_rng("merchant").getstate()
    replacement_requests = []

    def choose(request):
        if method in ("skip", "replace") and not replacement_requests:
            replacement_requests.append(request)
            assert player.gold == 200
            assert item.item is potion and not item.purchased
            return [0 if method == "skip" else 1]
        return [len(request.options) - 1]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    game_state.add_action(action)
    game_state.drive_actions()

    success = method in ("empty", "replace")
    assert player.gold == (200 - quote if success else 200)
    assert (potion in player.potions) is success
    if method == "replace":
        assert list(player.potions) == [potion, *before[1:]]
    elif not success:
        assert list(player.potions) == before
        assert get_rng("potion").getstate() == rng_before
        assert get_rng("merchant").getstate() == merchant_before
    assert item.purchased is (success and not courier)
    assert (item.item is not potion) is (success and courier)
