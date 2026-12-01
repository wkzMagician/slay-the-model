import pytest

from actions.card_choice import ShowCardRewardAction
from actions.misc import LeaveRoomAction
from actions.reward import AddEliteRelicAction, AddGoldAction, AddPotionAction, AddRelicAction, LosePotionAction
from actions.room_rewards import ClaimRoomRewardAction
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from potions.global_potions import FirePotion
from relics.global_relics.boss import CursedKey
from relics.global_relics.event import NlothHungryFace
from relics.global_relics.uncommon import BottledFlame, Matryoshka
from rooms.combat import CombatRoom
from rooms.treasure import TreasureRoom
from utils.types import RarityType, RoomType


def claim_index(request, kind):
    for index, option in enumerate(request.options):
        action = option.actions[0]
        if isinstance(action, ClaimRoomRewardAction) and isinstance(action.claim, kind) and option.enabled:
            return index
    pytest.fail(f"No enabled reward for {kind.__name__}")


def leave_index(request):
    return next(i for i, option in enumerate(request.options)
                if isinstance(option.actions[0], LeaveRoomAction))


@pytest.mark.parametrize("size", ["small", "medium", "large"])
def test_leave_unopened_chest_keeps_entry_rolls_and_skips_opening_hooks(size, monkeypatch):
    player = game_state.player
    key, mask, mat = CursedKey(), NlothHungryFace(), Matryoshka()
    player.relics = [key, mask, mat]
    room = TreasureRoom()
    rng = game_state.random_streams["treasure"]
    # Pick a seed whose natural first roll produces the requested chest.
    lower, upper = {"small": (0, 50), "medium": (50, 83), "large": (83, 100)}[size]
    seed = next(seed for seed in range(100) if lower <= StreamRandom(seed).randint(0, 99) < upper)
    rng.seed(seed)
    room.init()
    assert room.chest_type == size and rng.counter == 2
    before = game_state.random_streams.export_state()
    deck = list(player.deck)
    pool = game_state.relic_pools.remaining.copy()
    gold = player.gold
    monkeypatch.setattr(game_state, "_resolve_debug_selection", lambda request: [leave_index(request)])

    room.enter()
    assert game_state.drive_actions() is None

    assert room.should_leave and not room.chest_opened
    assert game_state.random_streams.export_state() == before
    assert player.gold == gold and list(player.deck) == deck and list(player.relics) == [key, mask, mat]
    assert not mask.chest_consumed and mat.chests_to_spawn == 2
    assert game_state.relic_pools.remaining == pool


@pytest.mark.parametrize("selected", [(), (AddGoldAction,), (AddRelicAction,), (AddGoldAction, AddRelicAction)])
def test_chest_retains_reserved_relic_when_player_leaves_rewards(selected, monkeypatch):
    player = game_state.player
    room = TreasureRoom()
    room.chest_type = "medium"
    room.chest_reward = (50, RarityType.COMMON)
    game_state.relic_pools.remaining["COMMON"] = ["Anchor", "Akabeko"]
    claims = iter(selected)
    start_gold = player.gold
    start_relics = list(player.relics)
    first_menu = True
    after_generation = None

    def choose(request):
        nonlocal first_menu, after_generation
        if request.title.key != "ui.room_rewards_title":
            return [0]
        if first_menu:
            assert list(player.relics) == start_relics and player.gold == start_gold
            assert game_state.relic_pools.remaining["COMMON"] == ["Akabeko"]
            after_generation = game_state.random_streams.export_state()
            first_menu = False
        kind = next(claims, None)
        return [claim_index(request, kind) if kind else leave_index(request)]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    room.enter()
    assert game_state.drive_actions() is None

    assert room.chest_opened and room.should_leave and not first_menu
    assert (player.gold > start_gold) == (AddGoldAction in selected)
    assert len(player.relics) == len(start_relics) + int(AddRelicAction in selected)
    assert game_state.random_streams.export_state() == after_generation
    assert game_state.relic_pools.remaining["COMMON"] == ["Akabeko"]


@pytest.mark.parametrize("elite", [False, True])
@pytest.mark.parametrize("policy", ["leave", "potion", "card", "bottle"])
def test_combat_claims_keep_prepared_draws_and_finish_nested_choices(elite, policy, monkeypatch):
    player = game_state.player
    room = CombatRoom(room_type=RoomType.ELITE if elite else RoomType.MONSTER)
    room.init()
    game_state.potion_drop_chance = 100
    player.potions.extend(FirePotion() for _ in range(player.potion_limit))
    bottle = BottledFlame()
    monkeypatch.setattr(AddEliteRelicAction, "draw", lambda _: bottle)
    gold = player.gold
    initial_deck = len(player.deck)
    initial_potions = list(player.potions)
    actions = room._handle_victory()
    after_generation = game_state.random_streams.export_state()
    seen_requests = []
    seen_claim = False

    def choose(request):
        nonlocal seen_claim
        title = request.title.key
        seen_requests.append(title)
        if title != "ui.room_rewards_title":
            return [0]  # Choose the first prepared card or bottle target.
        if not seen_claim:
            if policy == "potion":
                potion = next(option for option in request.options
                              if isinstance(option.actions[0], ClaimRoomRewardAction)
                              and isinstance(option.actions[0].claim, AddPotionAction))
                if not potion.enabled:
                    return [claim_index(request, LosePotionAction)]
                seen_claim = True
                return [claim_index(request, AddPotionAction)]
            if policy == "card":
                seen_claim = True
                return [claim_index(request, ShowCardRewardAction)]
            if policy == "bottle" and elite:
                seen_claim = True
                return [claim_index(request, AddRelicAction)]
        return [leave_index(request)]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    game_state.add_actions(actions)
    assert game_state.drive_actions() is None and room.should_leave
    assert player.gold == gold
    assert game_state.random_streams.export_state() == after_generation
    assert game_state.potion_drop_chance == 90
    assert (bottle.selected_card is not None) == (policy == "bottle" and elite)
    assert len(player.deck) == initial_deck + int(policy == "card")
    if policy == "potion":
        assert len(player.potions) == len(initial_potions)
        assert initial_potions[0] not in player.potions
    else:
        assert list(player.potions) == initial_potions
    if policy == "bottle" and elite:
        assert seen_requests[1] != "ui.room_rewards_title"
        assert seen_requests[2] == "ui.room_rewards_title"
