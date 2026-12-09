import pytest

from actions.card_choice import ShowCardRewardAction
from actions.combat import ModifyMaxHpAction
from actions.misc import LeaveRoomAction
from actions.reward import AddEliteRelicAction, AddGoldAction, AddPotionAction, AddRelicAction, LosePotionAction
from actions.room_rewards import ChooseRoomRewardsAction, ClaimRoomRewardAction
from enemies.act1.the_hexaghost import TheHexaghost
from enemies.act2.the_champ import TheChamp
from engine.card_pools import definitions, original_id, original_rarity
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from potions.global_potions import FirePotion
from relics.global_relics.boss import BustedCrown, CursedKey
from relics.global_relics.event import NlothHungryFace
from relics.global_relics.rare import PrayerWheel
from relics.global_relics.shop import PrismaticShard
from relics.global_relics.uncommon import BottledFlame, Matryoshka, QuestionCard, SingingBowl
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


@pytest.mark.parametrize("act,boss", [(1, TheHexaghost), (2, TheChamp)])
@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize("claims", [
    (),
    (AddGoldAction,),
    (AddPotionAction,),
    (ShowCardRewardAction,),
    (ShowCardRewardAction, AddPotionAction, AddGoldAction),
])
def test_boss_rewards_can_be_claimed_independently(act, boss, full, claims, monkeypatch):
    player = game_state.player
    game_state.current_act = act
    game_state.ascension = 20
    game_state.potion_drop_chance = 100
    if full:
        player.potions.extend(FirePotion() for _ in range(player.potion_limit))
    before_gold, before_deck, before_potions = player.gold, list(player.deck), list(player.potions)
    room = CombatRoom(enemies=[boss()], room_type=RoomType.BOSS)
    room.init()

    actions = room._handle_victory()
    menu = next(action for action in actions if isinstance(action, ChooseRoomRewardsAction))
    gold, potion, cards = menu.rewards
    assert isinstance(gold, AddGoldAction) and isinstance(potion, AddPotionAction)
    assert isinstance(cards, ShowCardRewardAction)
    assert (player.gold, list(player.deck), list(player.potions)) == (before_gold, before_deck, before_potions)
    after_generation = game_state.random_streams.export_state()
    remaining = list(claims)
    first_menu = True

    def choose(request):
        nonlocal first_menu
        if request.title.key == "ui.choose_random_card_to_add":
            return [0]
        assert request.title.key == "ui.room_rewards_title"
        if first_menu:
            assert player.gold == before_gold
            first_menu = False
        if not remaining:
            return [leave_index(request)]
        if remaining[0] is AddPotionAction and len(player.potions) == player.potion_limit:
            return [claim_index(request, LosePotionAction)]
        return [claim_index(request, remaining.pop(0))]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    game_state.add_actions(actions)
    assert game_state.drive_actions() is None and room.should_leave
    assert not first_menu and not remaining
    assert player.gold == before_gold + (gold.amount if AddGoldAction in claims else 0)
    assert list(player.deck) == before_deck + ([cards.candidates[0]] if ShowCardRewardAction in claims else [])
    expected_potions = before_potions
    if AddPotionAction in claims:
        expected_potions = before_potions[int(full):] + [potion.potion]
    assert list(player.potions) == expected_potions
    assert game_state.potion_drop_chance == 90
    assert game_state.random_streams.export_state() == after_generation


def test_boss_reward_matches_seed_17_snapshot():
    game_state.current_act = 1
    game_state.ascension = 20
    game_state.card_rarity_offset = 4
    game_state.potion_drop_chance = 30
    card_rng = game_state.random_streams["card"]
    card_rng.restore_state({"state0": "4872841742269531117", "state1": "1180890052119334242", "counter": 88})
    game_state.random_streams["misc"].seed(58)
    potion_rng = game_state.random_streams["potion"]
    potion_rng.restore_state({"state0": "3280661708256746123", "state1": "657710911048003161", "counter": 43})

    room = CombatRoom(enemies=[TheHexaghost()], room_type=RoomType.BOSS)
    room.init()
    menu = next(action for action in room._handle_victory() if isinstance(action, ChooseRoomRewardsAction))
    gold, cards = menu.rewards
    assert isinstance(gold, AddGoldAction) and gold.amount == 77
    assert isinstance(cards, ShowCardRewardAction)
    assert [original_id(card) for card in cards.candidates] == ["Berserk", "Fiend Fire", "Brutality"]
    assert card_rng.export_state() == {"state0": "6747503637794150444", "state1": "2331303284214796796", "counter": 95}
    assert potion_rng.counter == 44 and game_state.potion_drop_chance == 40
    assert game_state.card_rarity_offset == 5


@pytest.mark.parametrize("relics,count", [
    ([PrayerWheel], 3),
    ([QuestionCard, PrayerWheel], 4),
    ([BustedCrown], 1),
    ([QuestionCard, BustedCrown], 2),
    ([PrismaticShard, PrayerWheel], 3),
])
def test_boss_card_count_and_singing_bowl(relics, count, monkeypatch):
    player = game_state.player
    player.relics = [SingingBowl(), *(relic() for relic in relics)]
    old_max_hp, old_deck = player.max_hp, list(player.deck)
    room = CombatRoom(enemies=[TheHexaghost()], room_type=RoomType.BOSS)
    room.init()
    actions = room._handle_victory()
    menu = next(action for action in actions if isinstance(action, ChooseRoomRewardsAction))
    rewards = [reward for reward in menu.rewards if isinstance(reward, ShowCardRewardAction)]
    assert len(rewards) == 1
    assert len(rewards[0].candidates) == count
    assert all(original_rarity(card) == RarityType.RARE for card in rewards[0].candidates)
    if PrismaticShard in relics:
        assert any(definitions()[original_id(card)].namespace != player.namespace
                   for card in rewards[0].candidates)

    def choose(request):
        if request.title.key == "ui.choose_random_card_to_add":
            return [next(i for i, option in enumerate(request.options)
                         if isinstance(option.actions[0], ModifyMaxHpAction))]
        if player.max_hp == old_max_hp:
            return [claim_index(request, ShowCardRewardAction)]
        return [leave_index(request)]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    game_state.add_actions(actions)
    assert game_state.drive_actions() is None and room.should_leave
    assert player.max_hp == old_max_hp + 2 and list(player.deck) == old_deck
