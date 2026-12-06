import pytest

from actions.misc import LeaveRoomAction
from actions.reward import AddGoldAction, AddRelicAction
from actions.room_rewards import ClaimRoomRewardAction
from enemies.act1.cultist import Cultist
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from relics.global_relics.special import BlueKey, GreenKey, RedKey
from rooms.combat import CombatRoom
from rooms.rest import RestRoom
from rooms.treasure import TreasureRoom
from utils.compatible_random import java_round_float
from utils.types import RarityType, RoomType


def test_recall_acquires_one_ruby_key_and_ends_the_campfire(monkeypatch):
    player = game_state.player
    player.hp = 25
    room = RestRoom()

    def choose(request):
        return [next(i for i, option in enumerate(request.options)
                     if option.name.key == "rooms.RestRoom.recall")]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    before_rng = game_state.random_streams.export_state()
    room.enter()
    game_state.drive_actions()
    assert room.should_leave and player.hp == 25 and game_state.has_key(RedKey)
    assert game_state.random_streams.export_state() == before_rng
    assert "rooms.RestRoom.recall" not in {option.name.key for option in RestRoom()._build_rest_menu().options}
    AddRelicAction(RedKey()).execute()
    assert sum(isinstance(relic, RedKey) for relic in player.relics) == 1


@pytest.mark.parametrize("pick", ["key", "relic", "leave", "held"])
def test_sapphire_key_and_regular_chest_relic_are_linked(pick, monkeypatch):
    player = game_state.player
    if pick == "held":
        AddRelicAction(BlueKey()).execute()
    before_gold = player.gold
    game_state.relic_pools.remaining["COMMON"] = ["Anchor", "Akabeko"]
    room = TreasureRoom()
    room.chest_type = "medium"
    room.chest_reward = (50, RarityType.COMMON)
    reward_menus = 0

    def choose(request):
        nonlocal reward_menus
        if request.title.key != "ui.room_rewards_title":
            return [0]
        reward_menus += 1
        claims = {i: option.actions[0].claim for i, option in enumerate(request.options)
                  if isinstance(option.actions[0], ClaimRoomRewardAction)}
        if reward_menus == 1:
            key = next((i for i, claim in claims.items()
                        if isinstance(claim, AddRelicAction) and isinstance(claim.relic, BlueKey)), None)
            assert (key is None) == (pick == "held")
            if pick == "leave":
                return [next(i for i, option in enumerate(request.options)
                             if isinstance(option.actions[0], LeaveRoomAction))]
            if pick == "key":
                assert key is not None
                return [key]
            return [next(i for i, claim in claims.items() if isinstance(claim, AddRelicAction))]
        assert len(claims) == 1
        return [next(i for i, claim in claims.items() if isinstance(claim, AddGoldAction))]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    room.enter()
    game_state.drive_actions()
    assert room.chest_opened and room.should_leave
    assert (player.gold > before_gold) == (pick != "leave")
    assert game_state.has_key(BlueKey) == (pick in ("key", "held"))
    assert any(getattr(relic, "idstr", None) == "Anchor" for relic in player.relics) == (pick in ("relic", "held"))
    assert game_state.relic_pools.remaining["COMMON"] == ["Akabeko"]


@pytest.mark.parametrize("buff", range(4))
def test_burning_elite_rolls_one_shared_buff_for_the_whole_group(buff):
    game_state.current_act = 2
    seed = next(seed for seed in range(100) if StreamRandom(seed).randint(0, 3) == buff)
    rng = game_state.random_streams.map_rng
    rng.seed(seed)
    enemies = [Cultist(), Cultist()]
    baseline = [(enemy.hp, enemy.max_hp) for enemy in enemies]
    room = CombatRoom(enemies=enemies, room_type=RoomType.ELITE)
    room.burning_elite = True
    room.init()
    assert room.burning_elite_buff == buff and rng.counter == 1
    assert not game_state.has_key(GreenKey)
    for enemy, (hp, max_hp) in zip(enemies, baseline):
        if buff == 1:
            added = java_round_float(max_hp * 0.25)
            assert (enemy.hp, enemy.max_hp) == (hp + added, max_hp + added)
        else:
            name, amount = {0: ("Strength", 3), 2: ("Metallicize", 6), 3: ("Regeneration", 5)}[buff]
            power = enemy.get_power(name)
            assert power is not None and power.amount == amount
            assert (enemy.hp, enemy.max_hp) == (hp, max_hp)
