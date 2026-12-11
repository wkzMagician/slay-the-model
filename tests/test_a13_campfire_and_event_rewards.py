"""A13 campfire, event, and victory reward regressions."""

from typing import cast

import pytest

from actions.combat import AttackAction, DealDamageAction, PlayCardAction
from actions.reward import AddGoldAction, AddPotionAction, AddRelicAction, LosePotionAction
from actions.room_rewards import ClaimRoomRewardAction
from cards.ironclad.strike import Strike
from enemies.act1.cultist import Cultist
from enemies.act1.looter import Looter
from enemies.act2.mugger import Mugger
from engine.combat import Combat
from engine.game_state import game_state
from engine.messages import CombatEndedMessage, HealedMessage
from engine.random_streams import get_rng
from events.lab import Lab
from events.woman_in_blue import WomanInBlueEvent
from localization import LocalStr
from potions.global_potions import SmokeBomb
from relics.character.ironclad import BurningBlood, MagicFlower
from relics.global_relics.boss import BustedCrown, CoffeeDripper, FusionHammer
from relics.global_relics.common import DreamCatcher
from relics.global_relics.event import NlothHungryFace
from relics.global_relics.rare import Girya, Shovel, PeacePipe
from relics.global_relics.special import BlueKey, RedKey
from relics.global_relics.uncommon import Matryoshka, MeatOnBone, QuestionCard
from rooms.combat import CombatRoom
from rooms.rest import RestRoom
from rooms.treasure import TreasureRoom
from tests.test_designer_joust_protocol import choose, next_menu, open_event
from utils.result_types import GameTerminalState
from utils.types import RarityType


def enter_campfire():
    room = RestRoom()
    game_state.current_room = room
    room.enter()
    return room


def choose_named(key):
    index = next(i for i, option in enumerate(next_menu().options)
                 if isinstance(option.name, LocalStr) and option.name.key == key)
    choose(index)


def reward_claims():
    return {
        i: action.claim for i, option in enumerate(next_menu().options)
        for action in option.actions if isinstance(action, ClaimRoomRewardAction)
    }


def test_coffee_dripper_excludes_rest_and_campfire_leaves_if_no_activity_is_possible():
    player = game_state.player
    player.relics.extend([CoffeeDripper(), RedKey()])
    hp = player.hp = 30
    player.deck = [Strike()]
    room = enter_campfire()
    assert [cast(LocalStr, option.name).key for option in next_menu().options] == ["rooms.RestRoom.smith"]
    assert not room.should_leave
    choose(0)
    choose(0)
    assert game_state.drive_actions() is None and room.should_leave
    assert player.hp == hp and player.deck[0].upgrade_level == 1

    player.relics.append(FusionHammer())
    room = enter_campfire()
    assert game_state.drive_actions() is None and room.should_leave
    assert player.hp == hp


@pytest.mark.parametrize("smith", [True, False])
def test_card_choice_can_cancel_and_pick_a_campfire_action_again(smith):
    player = game_state.player
    card = Strike()
    player.deck = [card]
    player.relics.append(PeacePipe())
    key = "rooms.RestRoom.smith" if smith else "rooms.RestRoom.toke"
    room = enter_campfire()
    assert all(cast(LocalStr, option.name).key != "rooms.RestRoom.skip" for option in next_menu().options)
    choose_named(key)
    choose_named("ui.cancel")
    next_menu()
    assert not room.should_leave and player.deck == [card] and card.upgrade_level == 0
    choose_named(key)
    choose(0)
    assert game_state.drive_actions() is None and room.should_leave
    if smith:
        assert player.deck == [card] and card.upgrade_level == 1
    else:
        assert player.deck == []


def test_lift_persists_three_times_and_grants_strength_when_combat_starts():
    player = game_state.player
    girya = Girya()
    player.relics.append(girya)
    for remaining in (2, 1, 0):
        room = enter_campfire()
        choose_named("rooms.RestRoom.lift")
        assert game_state.drive_actions() is None and room.should_leave
        assert girya.uses_remaining == remaining
        assert player.get_power("Strength") is None
    enter_campfire()
    assert all(cast(LocalStr, option.name).key != "rooms.RestRoom.lift" for option in next_menu().options)
    choose_named("rooms.RestRoom.rest")
    assert game_state.drive_actions() is None
    Combat([Cultist()])._init_combat()
    assert game_state.drive_actions() is None
    assert getattr(player.get_power("Strength"), "amount", None) == 3


@pytest.mark.parametrize("roll,tier,relic_id", [
    (0, "COMMON", "Anchor"), (49, "COMMON", "Anchor"),
    (50, "UNCOMMON", "Kunai"), (82, "UNCOMMON", "Kunai"),
    (83, "RARE", "BirdFacedUrn"), (99, "RARE", "BirdFacedUrn"),
])
@pytest.mark.parametrize("claim", [False, True])
def test_shovel_fixes_tier_and_reserves_relic_before_optional_claim(roll, tier, relic_id, claim, monkeypatch):
    player = game_state.player
    player.relics.append(Shovel())
    game_state.relic_pools.remaining.update(COMMON=["Anchor"], UNCOMMON=["Kunai"], RARE=["BirdFacedUrn"])
    calls = []

    def tier_roll(low, high):
        calls.append((low, high))
        return roll

    monkeypatch.setattr(get_rng("relic"), "random_int", tier_roll)
    room = enter_campfire()
    choose_named("rooms.RestRoom.dig")
    reward = cast(AddRelicAction, reward_claims()[0])
    assert reward.relic.idstr == relic_id and game_state.relic_pools.remaining[tier] == []
    assert calls == [(0, 99)] and reward.relic not in player.relics
    choose(0 if claim else 1)
    assert game_state.drive_actions() is None and room.should_leave
    assert (reward.relic in player.relics) is claim
    assert calls == [(0, 99)]


@pytest.mark.parametrize("relics,count", [
    ([], 3), ([QuestionCard], 4), ([BustedCrown], 1), ([BustedCrown, QuestionCard], 2),
])
def test_dream_catcher_uses_normal_reward_count_and_can_be_declined(relics, count):
    player = game_state.player
    player.relics.extend([DreamCatcher(), *(factory() for factory in relics)])
    deck = list(player.deck)
    room = enter_campfire()
    choose_named("rooms.RestRoom.rest")
    menu = next_menu()
    assert len(menu.options) == count and not menu.must_select
    choose()
    assert game_state.drive_actions() is None and room.should_leave
    assert player.deck == deck


@pytest.mark.parametrize("factory,ascension,index,count,cost", [
    (Lab, 14, 0, 3, 0), (Lab, 15, 0, 2, 0),
    (WomanInBlueEvent, 0, 0, 1, 20), (WomanInBlueEvent, 0, 1, 2, 30),
    (WomanInBlueEvent, 15, 2, 3, 40),
])
@pytest.mark.parametrize("full,claim", [(False, False), (False, True), (True, False), (True, True)])
def test_event_potions_are_fixed_and_optional_with_or_without_space(factory, ascension, index, count, cost, full, claim):
    player = game_state.player
    player.potion_limit = 2
    old_potions = [SmokeBomb(), SmokeBomb()] if full else []
    player.potions.clear()
    for potion in old_potions:
        player.potions.append(potion)
    game_state.ascension = ascension
    player.gold = 60
    room = open_event(factory())
    choose(index)
    menu = next_menu()
    picks = [cast(AddPotionAction, option.actions[0]).potion for option in menu.options[:count]]
    assert player.gold == 60 - cost and list(player.potions) == old_potions and not room.should_leave
    assert all(option.enabled is not full for option in menu.options[:count])
    rng = game_state.random_streams["potion"].export_state()
    if claim and full:
        discard = next(i for i, option in enumerate(menu.options)
                       if any(isinstance(action, LosePotionAction) for action in option.actions))
        choose(discard)
        assert next_menu().options[0].actions[0].potion is picks[0]
    if claim:
        choose(0)
    if not claim or count > 1:
        choose_named("ui.leave_potion_rewards")
    assert game_state.drive_actions() is None and room.should_leave
    expected = [*old_potions[int(claim and full):], *picks[:int(claim)]]
    assert list(player.potions) == expected
    assert player.gold == 60 - cost and game_state.random_streams["potion"].export_state() == rng


@pytest.mark.parametrize("matryoshka", [False, True])
def test_hungry_face_removes_one_relic_but_preserves_chest_gold(matryoshka):
    player = game_state.player
    face = NlothHungryFace()
    player.relics.append(face)
    if matryoshka:
        player.relics.append(Matryoshka())
    gold = player.gold
    game_state.relic_pools.remaining.update(COMMON=["Anchor", "Vajra"], UNCOMMON=["Kunai"])
    room = TreasureRoom()
    room.chest_type = "small"
    room.chest_reward = (25, RarityType.COMMON)
    game_state.current_room = room
    room.enter()
    choose(0)
    rewards = reward_claims()
    cash_idx = next(i for i, reward in rewards.items() if isinstance(reward, AddGoldAction))
    cash = cast(AddGoldAction, rewards[cash_idx]).amount
    relics = [cast(AddRelicAction, reward).relic for reward in rewards.values() if isinstance(reward, AddRelicAction)]
    assert face.chest_consumed and player.gold == gold and 23 <= cash <= 28
    assert len(relics) == (2 if matryoshka else 0)
    if matryoshka:
        assert sum(isinstance(relic, BlueKey) for relic in relics) == 1
    else:
        assert game_state.relic_pools.remaining["COMMON"] == ["Vajra"]
    choose(cash_idx)
    if matryoshka:
        choose_named("ui.leave_room_rewards")
    assert game_state.drive_actions() is None and room.should_leave
    assert player.gold == gold + cash


@pytest.mark.parametrize("factory,initial_gold", [(Looter, 70), (Mugger, 5)])
@pytest.mark.parametrize("killed", [False, True])
def test_stolen_gold_is_only_available_to_claim_when_thief_dies(factory, initial_gold, killed):
    player = game_state.player
    thief = factory()
    room = CombatRoom(enemies=[thief])
    game_state.current_room = room
    combat = Combat([thief])
    room.combat = combat
    combat._init_combat()
    assert game_state.drive_actions() is None
    player.gold = initial_gold
    player.block = 30
    AttackAction(5, player, thief).execute()
    assert game_state.drive_actions() is None
    leftover = max(initial_gold - 15, 0)
    assert player.gold == leftover
    if killed:
        DealDamageAction(thief.hp + 5, target=thief, source=player).execute()
    else:
        thief.intentions["escape"].execute()
    assert game_state.drive_actions() is None
    assert combat._check_combat_end() == GameTerminalState.COMBAT_WIN
    assert player.gold == leftover
    game_state.add_actions(room._handle_victory())
    rewards = reward_claims()
    stolen = {i: cast(AddGoldAction, a) for i, a in rewards.items()
              if isinstance(a, AddGoldAction) and a.source == "stolen"}
    assert len(stolen) == int(killed)
    if killed:
        (idx, reward), = stolen.items()
        assert reward.amount == initial_gold - leftover
        choose(idx)
    choose_named("ui.leave_room_rewards")
    assert game_state.drive_actions() is None and room.should_leave
    assert player.gold == (initial_gold if killed else leftover)


@pytest.mark.parametrize("hp,flower", [(30, False), (40, False), (41, False), (30, True)])
def test_meat_on_bone_heals_before_burning_blood_at_real_victory(hp, flower, monkeypatch):
    player = game_state.player
    player.hp = hp
    player.max_hp = 80
    player.relics = [BurningBlood(), MeatOnBone()]
    if flower:
        player.relics.append(MagicFlower())
    player.deck = [Strike()] * 5
    enemy = Cultist()
    enemy.hp = 1
    observed = []
    publish = game_state.publish_message

    def record(message, **kwargs):
        if isinstance(message, (CombatEndedMessage, HealedMessage)):
            observed.append((type(message), player.hp))
        return publish(message, **kwargs)

    def select(request):
        return [next((i for i, option in enumerate(request.options)
                      if any(isinstance(action, PlayCardAction) for action in option.actions)), 0)]

    monkeypatch.setattr(game_state, "publish_message", record)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    assert Combat([enemy]).start() == GameTerminalState.COMBAT_WIN
    first = 18 if flower else 12
    second = 9 if flower else 6
    if hp <= 40:
        assert observed == [(HealedMessage, hp + first), (CombatEndedMessage, hp + first),
                            (HealedMessage, hp + first + second)]
    else:
        assert observed == [(CombatEndedMessage, hp), (HealedMessage, hp + second)]
