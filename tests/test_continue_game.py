import json
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

from actions.base import LambdaAction
from actions.display import MenuAction
from actions.map_selection import MoveToMapNodeAction
from engine import run_checkpoint as saves
from engine.game_flow import GameFlow
from engine.game_state import GameState, game_state
from engine.input_protocol import InputRequest, InputSubmission
from relics.global_relics.special import BlueKey, GreenKey, RedKey
from utils.result_types import GameTerminalState


def enter_first_floor():
    game_state.initialize_map()
    node = game_state.map_manager.get_available_moves()[0]
    game_state.add_action(MoveToMapNodeAction(node.floor, node.position))
    game_state.drive_actions()
    return saves.checkpoint_path(game_state)


def first_decision(state, request):
    combat = state.current_combat
    return dict(
        floor=state.current_floor, gold=state.player.gold, hp=state.player.hp,
        room=type(state.current_room).__name__, options=[str(o.name) for o in request.options],
        hand=[card.idstr for card in state.player.card_manager.piles["hand"]],
        enemies=[(enemy.idstr, enemy.hp, enemy.current_intention.name) for enemy in combat.enemies] if combat else [],
        streams=state.random_streams.export_state(),
    )


def test_restart_from_cli_matches_uninterrupted_room_and_rng(tmp_path, monkeypatch):
    monkeypatch.setattr(saves, "CHECKPOINT_DIR", tmp_path)
    checkpoint = enter_first_floor()
    before = checkpoint.read_bytes()
    expected = []

    def capture(request):
        expected.append(first_decision(game_state, request))
        # Saving from inside the fight must keep the entry snapshot intact.
        MenuAction(request)._save_game(game_state)
        return InputSubmission([LambdaAction(MenuAction(request)._exit_game)])

    monkeypatch.setattr(game_state, "resolve_input_request", capture)
    flow = GameFlow()
    flow.current_room = game_state.current_room
    assert flow._execute_enter_room_phase(game_state) == GameTerminalState.GAME_EXIT
    assert checkpoint.read_bytes() == before and len(expected) == 1
    # Invoke the real CLI entry point in another interpreter. Only input is scripted.
    script = """
import json, runpy, sys
from pathlib import Path
from engine import run_checkpoint as saves
from engine.game_state import GameState, game_state
from engine.input_protocol import InputSubmission
from actions.base import LambdaAction
from actions.display import MenuAction
facts = runpy.run_path('tests/test_continue_game.py')['first_decision']
saves.CHECKPOINT_DIR = Path(sys.argv[1])
def capture(state, request):
    assert state is game_state and state.runtime_context.game_state is state
    assert state.map_manager.random_streams is state.random_streams
    print()
    print('DECISION ' + json.dumps(facts(state, request), ensure_ascii=True))
    return InputSubmission([LambdaAction(MenuAction(request)._exit_game)])
GameState.resolve_input_request = capture
game_state.config.language = 'en'
game_state.config.mode = 'debug'
sys.argv = ['__main__.py', '--no-tui', '--load']
runpy.run_path('__main__.py', run_name='__main__')
"""
    process = subprocess.run([sys.executable, "-X", "utf8", "-c", script, str(tmp_path)],
                             cwd=Path(__file__).resolve().parents[1], capture_output=True,
                             encoding="utf8", timeout=30)
    assert process.returncode == 0, process.stderr
    observed = [json.loads(line[9:]) for line in process.stdout.splitlines() if line.startswith("DECISION ")]
    assert observed == json.loads(json.dumps(expected))


@pytest.mark.parametrize("phase", ["neo_room", "select_room"])
def test_menu_continue_resumes_correct_decision(phase, monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "CHECKPOINT_DIR", tmp_path)
    game_state.initialize_map()
    saves.save_boundary(game_state, phase)
    game_state.__init__()
    game_state.config.mode = "human"
    startup = []
    def select(request):
        startup.append(str(request.title))
        assert request.request_type == "startup"
        assert len(request.options) == 3
        return [1]
    monkeypatch.setattr(game_state.runtime_context, "default_resolve_human_selection", select)
    seen = []
    def exit_game(state, request):
        seen.append(str(request.title))
        if phase == "neo_room":
            assert len(request.options) == 4
        return InputSubmission([LambdaAction(MenuAction(request)._exit_game)])
    monkeypatch.setattr(GameState, "resolve_input_request", exit_game)
    GameFlow().launch(game_state)
    assert len(startup) == len(seen) == 1
    from localization import t
    assert seen == [t("ui.choose_blessings" if phase == "neo_room" else "ui.select_move")]


def test_legacy_automatic_room_save_and_corrupt_input(monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "CHECKPOINT_DIR", tmp_path)
    path = enter_first_floor()
    del game_state.checkpoint_phase
    path.write_bytes(pickle.dumps(game_state))
    assert saves.load_checkpoint(game_state, path.stem) == "enter_room"
    original = game_state.player
    path.write_bytes(b"not a checkpoint")
    with pytest.raises(saves.CheckpointError):
        saves.load_checkpoint(game_state, "latest")
    assert game_state.player is original


@pytest.mark.parametrize("act", [1, 2])
@pytest.mark.parametrize("choice", [0, 3], ids=["take", "skip"])
def test_boss_chest_entry_resume_matches_uninterrupted_transition(act, choice, monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "CHECKPOINT_DIR", tmp_path)
    game_state.current_act = act
    game_state.initialize_map()
    game_state.map_data.set_current_position(16, 0)
    game_state.boss_relic_pool.remaining = ["BlackStar", "Sozu", "RunicDome", "CursedKey"]
    floor = act * 17
    game_state.add_action(MoveToMapNodeAction(floor, 0))
    game_state.drive_actions()
    path = saves.checkpoint_path(game_state)
    checkpoint = path.read_bytes()

    def finish():
        flow = GameFlow()
        flow.phase_act = act
        flow.flow_phase = "enter_room"
        flow.current_room = game_state.current_room
        assert (game_state.current_act, game_state.current_floor) == (act, floor)
        menus = []
        def select(req):
            if getattr(req.title, "key", "") == "ui.choose_boss_relic":
                menus.append([str(option.name) for option in req.options])
                return [choice]
            return [0]
        with monkeypatch.context() as patch:
            patch.setattr(game_state, "_resolve_debug_selection", select)
            flow._execute_next_phase(game_state)
        assert (game_state.current_act, game_state.floor_in_act, game_state.current_floor) == (act + 1, 0, floor)
        flow._execute_next_phase(game_state)
        flow._execute_next_phase(game_state)
        flow._execute_next_phase(game_state)
        assert game_state.map_manager.act_id == act + 1
        assert game_state.boss_relic_pool.remaining == ["CursedKey"]
        relics = [getattr(r, "idstr") for r in game_state.player.relics]
        assert len(menus) == 1 and len(menus[0]) == 4
        assert ("BlackStar" in relics) == (choice == 0)
        encounters = game_state.map_manager.encounter_pool
        return (menus, relics, game_state.random_streams.export_state(), encounters.normal_queue,
                encounters.elite_queue, encounters.boss_queue, game_state.player.hp)

    expected = finish()
    path.write_bytes(checkpoint)
    assert saves.load_checkpoint(game_state, path.stem) == "enter_room"
    assert finish() == expected

    # Older entry checkpoints stored the destination chapter and an unspent pool.
    old = pickle.loads(checkpoint)
    old.current_act, old.floor_in_act = act + 1, 0
    old.current_room._boss_relic_choices = None
    old.boss_relic_pool.remaining = ["BlackStar", "Sozu", "RunicDome", "CursedKey"]
    path.write_bytes(pickle.dumps(old))
    assert saves.load_checkpoint(game_state, path.stem) == "enter_room"
    assert finish() == expected


@pytest.mark.parametrize("ascension", [0, 20])
@pytest.mark.parametrize("act,keys", [(3, False), (3, True), (4, True)])
def test_victory_room_current_and_legacy_checkpoints(act, keys, ascension, monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "CHECKPOINT_DIR", tmp_path)
    game_state.current_act = act
    game_state.ascension = ascension
    game_state.initialize_map()
    if keys:
        game_state.player.relics.extend([RedKey(), GreenKey(), BlueKey()])
    game_state.player.max_hp = 80
    game_state.player.hp = 40
    rows = game_state.map_data.nodes
    game_state.map_data.set_current_position(len(rows) - 2, 0)
    node = rows[-1][0]
    game_state.add_action(MoveToMapNodeAction(node.floor, node.position))
    game_state.drive_actions()
    path = saves.checkpoint_path(game_state)
    saved = path.read_bytes()
    streams = game_state.random_streams.export_state()

    def finish():
        flow = GameFlow()
        flow.current_room = game_state.current_room
        flow.flow_phase = "enter_room"
        flow.phase_act = act
        assert (game_state.current_act, game_state.current_floor) == (act, node.floor)
        assert game_state.random_streams.export_state() == streams
        result = flow._execute_next_phase(game_state)
        assert game_state.player.hp == 40
        if act == 3 and keys:
            assert result is None and flow.flow_phase == "complete_act"
            assert (game_state.current_act, game_state.floor_in_act, game_state.current_floor) == (4, 0, node.floor)
            for phase in ("complete_act", "init_act", "select_room"):
                assert flow.flow_phase == phase
                assert flow._execute_next_phase(game_state) is None
            assert game_state.current_floor == node.floor + 1
            assert game_state.player.hp == (70 if ascension == 20 else 80)
        else:
            assert result == GameTerminalState.GAME_WIN
            assert game_state.current_act == act and flow.flow_phase == "finished"
        return game_state.random_streams.export_state()

    expected = finish()
    old = pickle.loads(saved)
    old.current_act, old.floor_in_act = act + 1, 0
    for data in (saved, pickle.dumps(old)):
        path.write_bytes(data)
        assert saves.load_checkpoint(game_state, path.stem) == "enter_room"
        assert finish() == expected


@pytest.mark.parametrize("outcome", ["confirm", "cancel", "delete_error"])
def test_abandon_from_live_combat_menu(outcome, monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "CHECKPOINT_DIR", tmp_path)
    other = saves.save_checkpoint(GameState())
    other_data = other.read_bytes()
    current = enter_first_floor()
    before = current.read_bytes()
    game_state.config.mode = "human"
    game_state.config.human["show_menu_option"] = True
    monkeypatch.setattr("engine.runtime_context.is_stdin_interactive", lambda: True)

    if outcome == "delete_error":
        unlink = Path.unlink
        def deny_current(path, **kwargs):
            if path == current:
                raise PermissionError("fixture: checkpoint locked")
            unlink(path, **kwargs)
        monkeypatch.setattr(Path, "unlink", deny_current)

    choices = ["ui.open_menu", "ui.abandon_run"]
    choices.append("ui.cancel" if outcome == "cancel" else "ui.abandon_run")
    if outcome != "confirm":
        choices.extend(["ui.menu_return", "ui.open_menu", "ui.menu_exit"])

    def select(request):
        key = choices.pop(0)
        options = game_state.runtime_context.default_augment_human_options(request)
        if request.request_type == "confirmation":
            assert current.stem in str(request.title)
            assert [option.name.key for option in options] == ["ui.cancel", "ui.abandon_run"]
        return [next(i for i, option in enumerate(options) if getattr(option.name, "key", None) == key)]

    monkeypatch.setattr(game_state, "_resolve_human_selection", select)
    flow = GameFlow()
    flow.current_room = game_state.current_room
    result = flow._execute_enter_room_phase(game_state)
    assert not choices
    if outcome == "confirm":
        assert result == GameTerminalState.GAME_ABANDONED
        assert not current.exists()
    else:
        assert result == GameTerminalState.GAME_EXIT
        assert current.read_bytes() == before
    assert other.read_bytes() == other_data


def test_abandon_selected_save_at_startup(monkeypatch, tmp_path):
    monkeypatch.setattr(saves, "CHECKPOINT_DIR", tmp_path)
    other = enter_first_floor()
    other_data = other.read_bytes()
    target = saves.save_checkpoint(GameState())
    target.write_bytes(b"unreadable save")
    game_state.config.mode = "human"
    steps = iter(["pick", "cancel", "pick", "confirm", "new"])

    def select(request):
        step = next(steps)
        if step in ("cancel", "confirm"):
            assert request.request_type == "confirmation" and target.stem in str(request.title)
            return [int(step == "confirm")]
        if step == "new":
            assert all(target.stem not in str(option.name) for option in request.options)
            return [0]
        assert target.exists()
        return [next(i for i, option in enumerate(request.options)
                     if option.name.key == "ui.abandon_saved_run" and target.stem in str(option.name))]

    monkeypatch.setattr(game_state.runtime_context, "default_resolve_human_selection", select)
    flow = GameFlow()
    monkeypatch.setattr(flow, "start_game", lambda state: None)
    flow.launch(game_state)
    assert next(steps, None) is None
    assert not target.exists() and other.read_bytes() == other_data
