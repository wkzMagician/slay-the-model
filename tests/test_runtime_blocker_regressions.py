"""Approved runtime blockers: actual map/room flow, event combat and save IO."""
import os
import pickle
import pickletools
import random
from typing import cast

import pytest

from actions.card import AddCardAction
from actions.combat import EndTurnAction, ModifyMaxHpAction, PlayCardAction, UsePotionAction
from actions.display import InputRequestAction, MenuAction
from actions.card_choice import ShowCardRewardAction
from actions.reward import AddGoldAction, AddPotionAction, AddRelicAction
from actions.room_rewards import ClaimRoomRewardAction
from engine.card_pools import current_pools, definitions, original_id
from engine.combat import Combat
from engine.game_flow import GameFlow
from engine.input_protocol import InputRequest
from engine.game_state import game_state as state
from engine.random_streams import ROOM_DOMAINS, StreamRandom
from entities.collection import Collection
from events.dead_adventurer import DeadAdventurer
from events.hypnotizing_mushrooms import HypnotizingColoredMushrooms
from events.mind_bloom import MindBloom
from events.mysterious_sphere import MysteriousSphere
from events.the_colosseum import TheColosseum
from map.encounter_pool import EncounterPool
from map.map_manager import MapManager
from potions.global_potions import SmokeBomb
from relics.base import Relic
from relics.global_relics.boss import BustedCrown
from relics.global_relics.event import OddMushroom
from relics.global_relics.rare import PrayerWheel
from relics.global_relics.shop import SlingOfCourage
from relics.global_relics.special import BlueKey, RedKey, GreenKey, Circlet
from relics.global_relics.uncommon import MoltenEgg, QuestionCard, SingingBowl, WhiteBeastStatue
from rooms.combat import CombatRoom
from rooms.event import EventRoom
from rooms.victory import VictoryRoom
from utils.result_types import GameTerminalState
from utils.types import CardType, RarityType, RoomType


@pytest.mark.parametrize('act,ascension,floors', [
    (1, 0, [16]), (2, 20, [16]), (3, 0, [16]),
    (3, 20, [16, 17]), (4, 0, [3]), (4, 20, [3]),
])
def test_real_map_boss_nodes_produce_live_encounters(act, ascension, floors):
    state.current_act = act
    state.ascension = ascension
    manager = MapManager(seed=42, act_id=act)
    data = manager.generate_map()
    previous = next(n for n in data.nodes[floors[0] - 1] if 0 in n.connections_up)
    data.set_current_position(previous.floor - manager._get_act_start_floor(act), previous.position)
    names = []
    for floor in floors:
        created_room = manager.move_to_node(manager._get_act_start_floor(act) + floor, 0)
        assert isinstance(created_room, CombatRoom)
        room = cast(CombatRoom, created_room)
        assert room.enemies and all(e.hp > 0 for e in room.enemies)
        assert room.encounter_name
        room.init()
        assert room.combat is not None
        assert room.combat._check_combat_end() != GameTerminalState.COMBAT_WIN
        names.append(room.encounter_name)
    assert len(names) == len(set(names))


def test_empty_boss_is_rejected_before_combat_can_award_victory():
    room = CombatRoom(enemies=[], room_type=RoomType.BOSS)
    before = (state.player.hp, state.player.gold)
    with pytest.raises(ValueError, match='nonempty encounter'):
        room.init()
    assert room.combat is None
    assert before == (state.player.hp, state.player.gold)


@pytest.mark.parametrize('ascension', [0, 5, 19, 20])
def test_keyed_victory_room_advances_flow_and_heals_once(ascension):
    state.ascension = ascension
    state.current_act = 3
    state.floor_in_act = 18 if ascension >= 20 else 17
    state.player.max_hp = 80
    state.player.hp = 40
    state.player.relics.extend([RedKey(), GreenKey(), BlueKey()])
    room = VictoryRoom()
    state.current_room = room
    flow = GameFlow()
    flow.current_room = room
    flow.flow_phase = 'enter_room'
    assert flow._execute_enter_room_phase(state) is None
    assert flow.flow_phase == 'complete_act'
    assert state.player.hp == 40
    assert flow._execute_complete_act_phase(state) is None
    assert flow.flow_phase == 'init_act'
    assert state.player.hp == (80 if ascension < 5 else 70)
    healed = state.player.hp
    flow._execute_init_act_phase(state)
    assert state.map_manager.act_id == 4
    assert state.player.hp == healed
    door_floor = 52 if ascension >= 20 else 51
    assert state.current_floor == door_floor

    manager = state.map_manager
    map_data = manager.map_data
    campfire, shop = (row[0] for row in map_data.nodes[:2])
    assert manager.get_available_moves() == [campfire]
    assert map_data.get_current_node() is None
    before = state.random_streams["misc"].export_state()
    with pytest.raises(ValueError, match="available node"):
        manager.move_to_node(shop.floor, shop.position)
    assert state.random_streams["misc"].export_state() == before
    assert map_data.visited_path == []

    assert flow._execute_next_phase(state) is None and flow.flow_phase == "enter_room"
    assert flow.current_room.room_type == RoomType.REST
    assert map_data.get_current_node() is campfire
    assert state.current_floor == campfire.floor == door_floor + 1
    assert (state.current_act, state.floor_in_act) == (4, 1)
    room_rng = StreamRandom(state.random_streams.seed + campfire.floor).export_state()
    assert all(state.random_streams[name].export_state() == room_rng for name in ROOM_DOMAINS)
    assert flow._execute_next_phase(state) is None and flow.flow_phase == "select_room"

    assert manager.get_available_moves() == [shop]
    assert flow._execute_next_phase(state) is None and flow.flow_phase == "enter_room"
    assert flow.current_room.room_type == RoomType.MERCHANT
    assert state.current_floor == shop.floor == door_floor + 2
    assert (state.current_act, state.floor_in_act) == (4, 2)
    assert map_data.visited_path == [(0, campfire.position), (1, shop.position)]

    for offset, kind in ((3, RoomType.ELITE), (4, RoomType.BOSS), (5, RoomType.VICTORY)):
        [node] = manager.get_available_moves()
        assert (node.floor, node.room_type) == (door_floor + offset, kind)
        destination = manager.move_to_node(node.floor, node.position)
        assert destination.room_type == kind and state.current_floor == node.floor
        assert (state.current_act, state.floor_in_act) == (4, offset)
    assert destination.enter() == GameTerminalState.GAME_WIN


@pytest.mark.parametrize('act', [3, 4])
def test_victory_without_keys_or_after_heart_remains_terminal(act):
    state.current_act = act
    state.player.relics.clear()
    assert VictoryRoom().enter() == GameTerminalState.GAME_WIN


def test_real_exhausted_event_pool_advances_to_room_selection():
    import events  # noqa: F401
    from events.event_pool import event_pool
    # Use the actual consume API, not a replacement empty provider.
    for ident in event_pool.get_all_registered_events():
        event_pool.mark_event_used(ident)
    room = EventRoom()
    state.current_room = room
    flow = GameFlow()
    flow.current_room = room
    flow.flow_phase = 'enter_room'
    assert flow._execute_enter_room_phase(state) is None
    assert flow.flow_phase == 'select_room'
    assert flow.current_room is None
    assert state.action_queue.is_empty()


@pytest.mark.parametrize('ascension', [0, 15])
@pytest.mark.parametrize('mode', ['mushroom_win', 'mushroom_statue_win', 'mushroom_duplicate_win',
                                  'mushroom_duplicate_decline_win', 'mushroom_escape', 'mushroom_death', 'dead_escape',
                                  'colosseum_first_escape', 'colosseum_first_death', 'colosseum_second_escape',
                                  'colosseum_second_win', 'colosseum_second_death', 'colosseum_cowardice',
                                  'sphere_win', 'sphere_escape', 'mind_win', 'mind_smoke_blocked',
                                  'mind_death', 'dead_win', 'dead_lagavulin_win', 'dead_sentries_win',
                                  'dead_death', 'dead_no_relic_escape'])
def test_native_event_fight_and_smoke_bomb_finish_room(monkeypatch, ascension, mode):
    state.ascension = ascension
    state.config.auto_select = False
    state.config.debug['select_type'] = 'first'
    random.seed(42)
    state.player.potions.clear()
    smoke_blocked = mode == 'mind_smoke_blocked'
    wins = mode.endswith('_win') or mode == 'colosseum_cowardice' or smoke_blocked
    dies = mode.endswith('_death')
    event_card_reward = mode.startswith(('mushroom', 'dead', 'colosseum'))
    if event_card_reward:
        state.player.relics.append(PrayerWheel())
    mushroom_duplicate = mode.startswith('mushroom_duplicate')
    circlet = Circlet()
    if mushroom_duplicate:
        state.player.relics.extend([OddMushroom(), circlet])
    if mode.startswith('colosseum'):
        state.player.relics.extend([WhiteBeastStatue(), SlingOfCourage()])
    size = 3
    if mode == 'mushroom_statue_win':
        state.player.relics.extend([WhiteBeastStatue(), QuestionCard(), MoltenEgg()])
        size = 4
    elif mode == 'dead_lagavulin_win':
        state.player.relics.append(BustedCrown())
        size = 1
    elif mode == 'dead_sentries_win':
        state.player.relics.append(SingingBowl())
    if mode.startswith('mushroom'):
        event = HypnotizingColoredMushrooms()
    elif mode.startswith('dead'):
        event = DeadAdventurer()
        if mode.endswith('_win'):
            event.elite_type = {
                'dead_win': 'gremlin_nob',
                'dead_lagavulin_win': 'lagavulin',
                'dead_sentries_win': 'sentries',
            }[mode]
        # Isolate the encounter branch; enemies, combat and potion remain real.
        monkeypatch.setattr(event, '_get_elite_chance', lambda: 100)
        if mode == 'dead_no_relic_escape':
            event.rewards.remove("relic")
    elif mode.startswith('sphere'):
        state.current_act = 3
        state.current_floor = 42
        event = MysteriousSphere()
    elif mode.startswith('mind'):
        state.current_act = 3
        state.current_floor = 42
        event = MindBloom()
    else:
        state.current_act = 2
        state.current_floor = 28
        event = TheColosseum()
    if smoke_blocked or not (wins or dies):
        state.player.potions.append(SmokeBomb())
    room = EventRoom()
    state.current_room = room
    flow = GameFlow()
    flow.current_room = room
    flow.flow_phase = 'enter_room'
    combats = []
    initial_enemies = []
    requests = []
    before = (state.player.gold, len(state.player.deck), len(state.player.relics))
    initial_pools = {
        "COMMON": ["Anchor", "Vajra"],
        "UNCOMMON": ["Kunai", "Shuriken"],
        "RARE": ["BirdFacedUrn", "Calipers"],
    }
    if mode == 'colosseum_second_win':
        initial_pools["UNCOMMON"] = ["QuestionCard", "Shuriken"]
    state.relic_pools.remaining.update({tier: keys.copy() for tier, keys in initial_pools.items()})
    reserved = []
    relic_stream = state.random_streams["relic"]
    initial_relic_counter = relic_stream.counter
    hp_rng = state.random_streams["monster_hp"]
    initial_hp_counter = hp_rng.counter
    mushroom_menus = []
    outcomes = []
    start_combat = Combat.start
    streams = state.random_streams
    card_state = streams["card"].export_state()
    random_state = streams["card_random"].export_state()
    rarity_offset = state.card_rarity_offset
    card_menus = []
    potion_rewards = []
    chance_before = state.potion_drop_chance
    potion_rng = streams["potion"]
    potion_counter_before = potion_rng.counter
    claim = mode not in ('mushroom_statue_win', 'dead_sentries_win')
    claim_relic = mode not in ('mushroom_statue_win', 'dead_sentries_win', 'mushroom_duplicate_decline_win')
    gold_claims = []
    added_reward = []

    def observe_result(combat):
        nonlocal card_state, random_state, rarity_offset
        if event_card_reward:
            assert streams["card"].export_state() == card_state
        result = start_combat(combat)
        outcomes.append(result)
        card_state = streams["card"].export_state()
        random_state = streams["card_random"].export_state()
        rarity_offset = state.card_rarity_offset
        return result

    def choose(req):
        nonlocal card_state
        requests.append(req)
        assert len(requests) < 90
        combat = state.current_combat
        if combat is not None and not combat.combat_ended:
            if smoke_blocked:
                assert not any(isinstance(action, UsePotionAction)
                               for option in req.options for action in option.actions)
            if combat not in combats:
                combats.append(combat)
                initial_enemies.append([type(e).__name__ for e in combat.enemies])
                if isinstance(event, TheColosseum):
                    assert combat.elite_trigger is (len(combats) == 2)
                    assert getattr(state.player.get_power("Strength"), "amount", 0) == (2 if len(combats) == 2 else 0)
                if isinstance(event, HypnotizingColoredMushrooms):
                    assert hp_rng.counter == initial_hp_counter + 3
                    assert [enemy.formation_position for enemy in combat.enemies] == [-450, -145, 180]
                    minimum = 24 if ascension >= 7 else 22
                    assert all(minimum <= enemy.hp <= 28 for enemy in combat.enemies)
                reserved.append([
                    keys[0] for tier, keys in initial_pools.items()
                    if state.relic_pools.remaining[tier] == keys[1:]
                ])
                assert len(state.player.relics) == before[2]
                win = wins or (
                    mode.startswith('colosseum_second') and len(combats) == 1)
                if win:
                    for enemy in combat.enemies:
                        enemy.hp = 1  # Native attack/win path; not a fake combat result.
                elif dies:
                    state.player.hp = 1
                if mode.startswith('dead'):
                    assert relic_stream.counter == (
                        initial_relic_counter + (mode != 'dead_no_relic_escape')
                    )
            escape = not wins and not (
                mode.startswith('colosseum_second') and len(combats) == 1)
            index = next((i for i, option in enumerate(req.options) if option.enabled
                and not (escape and dies) and any(
                isinstance(a, UsePotionAction) if escape else
                isinstance(a, PlayCardAction) and a.card.card_type == CardType.ATTACK
                for a in option.actions)), None)
            if index is None:
                index = next((i for i, o in enumerate(req.options)
                              if any(isinstance(a, EndTurnAction) for a in o.actions)), None)
            if index is None:
                index = next(i for i, o in enumerate(req.options) if o.enabled)
        else:
            if getattr(req.title, 'key', None) == 'ui.room_rewards_title':
                assert outcomes[-1] == GameTerminalState.COMBAT_WIN
                offered = {
                    i: action.claim for i, option in enumerate(req.options)
                    for action in option.actions if isinstance(action, ClaimRoomRewardAction)
                }
                if mushroom_duplicate:
                    relic_rewards = [receipt.relic for receipt in offered.values() if isinstance(receipt, AddRelicAction)]
                    if relic_rewards:
                        assert len(relic_rewards) == 1 and isinstance(relic_rewards[0], Circlet)
                for reward_type in (ShowCardRewardAction, AddPotionAction, AddGoldAction, AddRelicAction):
                    for i, receipt in offered.items():
                        if not isinstance(receipt, reward_type):
                            continue
                        if isinstance(receipt, AddRelicAction) and not claim_relic:
                            continue
                        if isinstance(receipt, AddPotionAction):
                            potion_rewards.append(receipt.potion)
                        if isinstance(receipt, AddGoldAction):
                            gold_claims.append(receipt.amount)
                        return state._build_submission(req.options, [i])
                return state._build_submission(req.options, [len(req.options) - 1])
            if getattr(req.title, 'key', None) == 'ui.potion_rewards_title':
                assert outcomes[-1] == GameTerminalState.COMBAT_WIN
                if isinstance(event, TheColosseum):
                    assert len(combats) == 2
                receipt = req.options[0].actions[0]
                assert isinstance(receipt, AddPotionAction)
                potion_rewards.append(receipt.potion)
                return state._build_submission(req.options, [0])
            if event_card_reward and getattr(req.title, 'key', None) == 'ui.choose_random_card_to_add':
                assert outcomes[-1] == GameTerminalState.COMBAT_WIN
                assert streams["card_random"].export_state() == random_state
                assert len(state.player.relics) == before[2]
                cards = [a.card for option in req.options for a in option.actions if isinstance(a, AddCardAction)]
                card_menus.append(cards)
                assert len(cards) == size
                reference = StreamRandom(0)
                reference.restore_state(card_state)
                offset = rarity_offset
                picked = []
                for _ in range(size):
                    roll = reference.random_int(99) + offset
                    rarity = 'RARE' if roll < 3 else 'UNCOMMON' if roll < 40 else 'COMMON'
                    if rarity == 'RARE':
                        offset = 5
                    elif rarity == 'COMMON':
                        offset = max(-40, offset - 1)
                    pool = current_pools().current[(state.player.namespace, rarity)]
                    card_id = pool[reference.random_int(len(pool) - 1)]
                    while card_id in picked:
                        card_id = pool[reference.random_int(len(pool) - 1)]
                    picked.append(card_id)
                assert [original_id(card) for card in cards] == picked
                chance = (0.0, 0.25)[state.current_act - 1] / (2 if ascension >= 12 else 1)
                for actual, card_id in zip(cards, picked, strict=True):
                    expected = definitions()[card_id].make_card()
                    if (definitions()[card_id].rarity != 'RARE' and reference.random_boolean(chance)
                            or mode == 'mushroom_statue_win' and expected.card_type is CardType.ATTACK):
                        expected.upgrade()
                    assert actual.upgrade_level == expected.upgrade_level
                assert state.card_rarity_offset == offset
                assert streams["card"].export_state() == reference.export_state()
                card_state = reference.export_state()
                if mode == 'dead_sentries_win':
                    assert isinstance(req.options[-1].actions[0], ModifyMaxHpAction)
                    return state._build_submission(req.options, [len(req.options) - 1])
                if claim:
                    added_reward.append(cards[0])
                return state._build_submission(req.options, [0] if claim else [])
            if isinstance(event, HypnotizingColoredMushrooms):
                mushroom_menus.append((len(req.options), hp_rng.counter - initial_hp_counter))
            index = 1 if mode == 'colosseum_cowardice' and combats else 0
        return state._build_submission(req.options, [index])

    monkeypatch.setattr(state, 'resolve_input_request', choose)
    monkeypatch.setattr(Combat, 'start', observe_result)
    monkeypatch.setattr('rooms.event.get_random_events', lambda **_: [event])
    result = flow._execute_enter_room_phase(state)
    if dies:
        assert result == GameTerminalState.GAME_LOSE
        assert flow.flow_phase == 'finished'
        assert outcomes[-1] == GameTerminalState.GAME_LOSE
        assert state.player.is_dead()
    else:
        assert result is None
        assert event.event_ended
        assert flow.flow_phase == 'select_room'
        assert flow.current_room is None
    second_fight = mode.startswith('colosseum_second')
    assert potion_rng.counter >= potion_counter_before + outcomes.count(GameTerminalState.COMBAT_WIN)
    if GameTerminalState.COMBAT_WIN not in outcomes:
        assert state.potion_drop_chance == chance_before
        assert potion_rng.counter == potion_counter_before
    if mode == 'mushroom_statue_win':
        assert list(state.player.potions) == potion_rewards
        assert len(potion_rewards) == 1
        assert state.potion_drop_chance == chance_before - 10
    if isinstance(event, TheColosseum):
        assert state.potion_drop_chance == chance_before - 10 * outcomes.count(GameTerminalState.COMBAT_WIN)
        assert len(potion_rewards) == int(mode == 'colosseum_second_win')
    if event_card_reward:
        assert len(card_menus) == int(mode.endswith('_win'))
        assert streams["card"].export_state() == card_state
        assert streams["card_random"].export_state() == random_state
        assert len(state.player.deck) == before[1] + len(added_reward)
        assert all(card in state.player.deck for card in added_reward)
    assert len(combats) == (2 if second_fight else 1)
    if second_fight:
        assert outcomes[0] == GameTerminalState.COMBAT_WIN
        assert reserved == [[], [initial_pools["UNCOMMON"][0], "BirdFacedUrn"]]
    elif mode.startswith(('sphere', 'mind')):
        assert reserved == [["BirdFacedUrn"]]
    elif mode.startswith('dead') and mode != 'dead_no_relic_escape':
        assert len(reserved[0]) == 1
    else:
        assert reserved == [[]]
    for tier, keys in initial_pools.items():
        assert state.relic_pools.remaining[tier] == (keys[1:] if keys[0] in reserved[-1] else keys)
    if mode.startswith('mushroom'):
        assert initial_enemies[0] == ['FungiBeast'] * 3
        assert mushroom_menus == [(2, 0), (1, 3)]
    if mode.startswith('sphere'):
        assert initial_enemies[0] == ['OrbWalker'] * 2
    if mode.startswith('mushroom') and wins:
        assert sum(isinstance(r, OddMushroom) for r in state.player.relics) == int(mushroom_duplicate or claim_relic)
        if mushroom_duplicate:
            assert sum(isinstance(r, Circlet) for r in state.player.relics) == 1
            assert circlet.counter == 1 + int(claim_relic)
        assert len(gold_claims) == 1 and 20 <= gold_claims[0] <= 30
        assert state.player.gold == before[0] + gold_claims[0]
    elif mode == 'sphere_win':
        assert 45 <= state.player.gold - before[0] <= 55
        assert len(state.player.deck) == before[1] + 1
        assert len(state.player.relics) == before[2] + 1
        relic = state.player.relics[-1]
        assert isinstance(relic, Relic) and relic.rarity == RarityType.RARE
    elif mode in ('mind_win', 'mind_smoke_blocked') or mode.startswith(('dead', 'colosseum')) and mode.endswith('_win'):
        acquired = state.player.relics[before[2]:]
        ids = [relic.idstr for relic in acquired if isinstance(relic, Relic)]
        expected_ids = ["BirdFacedUrn", initial_pools["UNCOMMON"][0]] if second_fight else reserved[-1]
        assert ids == (expected_ids if claim_relic else [])
        if second_fight:
            assert state.player.gold == before[0] + 100
        if smoke_blocked:
            assert len(state.player.potions) == 1 and isinstance(state.player.potions[0], SmokeBomb)
    elif mode == 'colosseum_cowardice':
        assert before == (state.player.gold, len(state.player.deck), len(state.player.relics))
    else:
        assert not state.player.potions
        assert before == (state.player.gold, len(state.player.deck), len(state.player.relics))
        assert all(e.hp > 0 for e in combats[-1].enemies)
        if isinstance(event, TheColosseum):
            assert event.first_fight_done == second_fight


@pytest.mark.parametrize("mushroom", [False, True])
def test_event_options_without_combat_do_not_generate_card_rewards(monkeypatch, mushroom):
    state.config.auto_select = False
    if mushroom:
        event = HypnotizingColoredMushrooms()
        choices = iter([1])
    else:
        event = DeadAdventurer()
        monkeypatch.setattr(event, "_get_elite_chance", lambda: 0)
        choices = iter([0, 1])
    before = state.random_streams["card"].export_state()
    room = EventRoom()
    room.selected_event = event
    state.current_room = room

    monkeypatch.setattr(state, "_resolve_debug_selection", lambda request: [next(choices)])
    room.enter()
    assert state.drive_actions() is None and room.should_leave
    assert state.random_streams["card"].export_state() == before
    assert state.current_combat is None


@pytest.mark.parametrize('act', [1, 2, 3, 4])
def test_encounter_pool_roundtrip_preserves_rng_and_factory_tables(act):
    pool = EncounterPool(seed=42, act_id=act)
    pool.get_elite_encounter(floor=8)
    restored = pickle.loads(pickle.dumps(pool))
    assert restored.rng.getstate() == pool.rng.getstate()
    assert restored.easy_pool == pool.easy_pool
    assert restored.hard_pool == pool.hard_pool
    assert restored.elite_pool == pool.elite_pool
    assert restored.boss_pool == pool.boss_pool
    assert restored.get_boss_encounter(floor=3 if act == 4 else 16)[1] == pool.get_boss_encounter(floor=3 if act == 4 else 16)[1]
    for factory, _ in restored.easy_pool.values():
        assert factory()


def save_fixture_path(monkeypatch, tmp_path):
    import engine.run_checkpoint as checkpoints

    monkeypatch.setattr(checkpoints, "CHECKPOINT_DIR", tmp_path)
    return checkpoints.checkpoint_path(state)


@pytest.mark.parametrize('act', [1, 2, 3, 4])
def test_native_save_writes_complete_snapshot_without_changing_rng(monkeypatch, tmp_path, act):
    target = save_fixture_path(monkeypatch, tmp_path)
    state.config.ai['api_key'] = ''
    state.current_act = act
    state.initialize_map()
    target.write_bytes(b'previous snapshot')
    before = (random.getstate(), state.map_manager.encounter_pool.rng.getstate())
    MenuAction(InputRequest(options=[]))._save_game(state)
    assert target.stat().st_size > 100
    assert list(pickletools.genops(target.read_bytes()))[-1][0].name == 'STOP'
    assert before == (random.getstate(), state.map_manager.encounter_pool.rng.getstate())
    assert not list(tmp_path.glob('.*.tmp'))
    with target.open('rb') as stream:
        restored = pickle.load(stream)
    assert restored.current_act == act
    assert len(restored.player.relics) == len(state.player.relics)
    assert restored.player.relics.limit == cast(Collection, state.player.relics).limit


@pytest.mark.parametrize('failure', ['dump', 'replace'])
def test_failed_save_preserves_old_snapshot_and_cleans_temporary_file(monkeypatch, tmp_path, failure):
    target = save_fixture_path(monkeypatch, tmp_path)
    target.write_bytes(b'previous snapshot')
    def fail_dump(obj, stream):
        stream.write(b'partial data')
        raise pickle.PicklingError('controlled save failure')
    def fail_replace(src, dst):
        raise OSError('controlled replace failure')
    if failure == 'dump':
        monkeypatch.setattr(pickle, 'dump', fail_dump)
    else:
        monkeypatch.setattr(os, 'replace', fail_replace)
    with pytest.raises((pickle.PicklingError, OSError), match='controlled'):
        MenuAction(InputRequest(options=[]))._save_game(state)
    assert target.read_bytes() == b'previous snapshot'
    assert not list(tmp_path.glob('.*.tmp'))
