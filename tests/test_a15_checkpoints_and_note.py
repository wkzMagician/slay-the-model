"""A15 checkpoints and note storage through normal menu and flow boundaries."""

import json
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

import engine.run_checkpoint as checkpoints
from actions.combat import LoseHPAction
from actions.display import MenuAction
from actions.map_selection import MoveToMapNodeAction
from cards.ironclad.strike import Strike
from engine.game_flow import GameFlow
from engine.game_state import GameState, game_state
from engine.input_protocol import InputRequest
from events import a_note_for_yourself as note
from localization import LocalStr
from potions.global_potions import SmokeBomb
from relics.global_relics.common import MawBank
from relics.global_relics.event import BloodyIdol
from rooms.rest import RestRoom
from rooms.victory import VictoryRoom
from tests.test_designer_joust_protocol import choose, next_menu, open_event


def menu_choice(key):
    return next(i for i, option in enumerate(next_menu().options)
                if isinstance(option.name, LocalStr) and option.name.key == key)


def test_big_fish_live_menu_writes_a_checkpoint_that_decodes_in_a_new_process():
    from events.big_fish import BigFishEvent

    player = game_state.player
    player.potions.append(SmokeBomb())
    game_state.config.ai["api_key"] = "fixture-value"
    room = open_event(BigFishEvent())
    original = next_menu()
    game_state.pending_input_request = None
    MenuAction(original).execute()

    choose(menu_choice("ui.menu_save"))
    assert next_menu().title.key == "ui.menu_title"
    choose(menu_choice("ui.menu_return"))
    assert next_menu() is original
    assert not room.should_leave
    assert game_state.config.ai["api_key"] == "fixture-value"

    probe = subprocess.run(
        [sys.executable, "-c", """
import json, pickle, sys
from pathlib import Path
with Path(sys.argv[1]).open('rb') as stream:
    state = pickle.load(stream)
print(json.dumps({
    'relics': [r.idstr for r in state.player.relics],
    'relic_limit': state.player.relics.limit,
    'potions': [p.idstr for p in state.player.potions],
    'potion_limit': state.player.potions.limit,
    'pending': state.pending_input_request is not None,
    'actions': len(state.action_queue.queue),
    'event': type(state.current_room.triggered_event).__name__,
    'api_key': state.config.ai['api_key'],
    'runtime_bound': state.runtime_context.game_state is state,
}))
""", str(checkpoints.checkpoint_path(game_state))],
        cwd=Path(__file__).resolve().parent.parent, capture_output=True, text=True, check=True,
    )
    facts = json.loads(probe.stdout.splitlines()[-1])
    assert facts == {
        "relics": ["BurningBlood"], "relic_limit": getattr(player.relics, "limit"),
        "potions": ["SmokeBomb"], "potion_limit": player.potion_limit,
        "pending": False, "actions": 0, "event": "BigFishEvent", "api_key": "",
        "runtime_bound": True,
    }


def test_real_map_move_writes_one_checkpoint_after_floor_effects(monkeypatch):
    game_state.initialize_map()
    player = game_state.player
    player.relics.extend([MawBank(), BloodyIdol()])
    player.hp -= 10
    hp = player.hp
    gold = player.gold
    assert game_state.map_manager is not None
    node = game_state.map_manager.get_available_moves()[0]
    writes = []
    save = checkpoints.save_checkpoint

    def observe(state):
        path = save(state)
        writes.append(path)
        return path

    monkeypatch.setattr(checkpoints, "save_checkpoint", observe)
    game_state.add_action(MoveToMapNodeAction(node.floor, node.position))
    assert game_state.drive_actions() is None

    (path,) = writes
    with path.open("rb") as stream:
        restored = pickle.load(stream)
    assert restored.current_floor == game_state.current_floor == node.floor
    assert restored.current_room.room_type == node.room_type
    assert restored.map_data.get_current_node().position == node.position
    assert restored.player.gold == gold + 12 and restored.player.hp == hp + 5
    assert restored.random_streams.export_state() == game_state.random_streams.export_state()
    assert restored.map_manager.random_streams is restored.random_streams
    assert restored.runtime_context.game_state is restored
    assert game_state.drive_actions() is None and restored.drive_actions() is None
    assert writes == [path]


@pytest.mark.parametrize("ending", ["act3_win", "act4_win", "death", "exit"])
def test_normal_terminal_flow_retires_only_its_checkpoint(ending, monkeypatch):
    other_state = GameState()
    other_path = checkpoints.save_checkpoint(other_state)
    flow = GameFlow()
    path = None

    def prepared_start(state):
        nonlocal path
        if ending in ("act3_win", "act4_win"):
            state.current_act = 4 if ending == "act3_win" else 5
            room = VictoryRoom()
        else:
            room = RestRoom()
            room._entered = True
            if ending == "death":
                state.add_action(LoseHPAction(amount=state.player.hp))
            else:
                state.add_action(MenuAction(InputRequest(options=[])))
        state.current_room = room
        flow.current_room = room
        flow.flow_phase = "enter_room"
        MenuAction(InputRequest(options=[]))._save_game(state)
        path = checkpoints.checkpoint_path(state)
        assert path.exists()

    def choose_exit(request):
        return [next(i for i, option in enumerate(request.options)
                     if isinstance(option.name, LocalStr) and option.name.key == "ui.menu_exit")]

    monkeypatch.setattr(flow, "_execute_init_act_phase", prepared_start)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose_exit)
    flow.start_game(game_state)
    assert path is not None and path.exists() is (ending == "exit")
    assert other_path.exists()


@pytest.mark.parametrize("outcome", ["next_run", "leave", "ignore", "retry"])
def test_note_only_commits_at_room_exit(outcome, monkeypatch, tmp_path):
    storage = tmp_path / "note.json"
    monkeypatch.setattr(note, "STORAGE_FILE", storage)
    old = {"namespace": "ironclad", "name": "IronWave", "upgrade_level": 1}
    note._save_stored_card(old)
    original = storage.read_bytes()
    strike = Strike()
    strike.upgrade()
    game_state.player.deck = [strike]

    room = open_event(note.ANoteForYourself())
    choose(1 if outcome == "ignore" else 0)
    if outcome != "ignore":
        choose(0)
    assert game_state.drive_actions() is None and room.should_leave
    assert storage.read_bytes() == original
    if outcome == "next_run":
        game_state.begin_run()
        assert note._received_card().idstr == "ironclad.IronWave"
        return
    if outcome == "retry":
        def fail_replace(*args):
            raise OSError("write failed")

        with monkeypatch.context() as patch:
            patch.setattr("utils.atomic_file.os.replace", fail_replace)
            with pytest.raises(OSError, match="write failed"):
                room.leave()
        assert storage.read_bytes() == original
        assert not list(tmp_path.glob(".*.tmp"))

    flow = GameFlow()
    flow.flow_phase = "enter_room"
    flow.current_room = room
    setattr(room, "_entered", True)
    assert flow._execute_enter_room_phase(game_state) is None
    if outcome == "ignore":
        assert storage.read_bytes() == original and game_state.player.deck == [strike]
    else:
        assert note._load_stored_card() == note._card_to_dict(strike)

    # A second leave cannot overwrite a newer record.
    note._save_stored_card(old)
    room.leave()
    assert storage.read_bytes() == original
