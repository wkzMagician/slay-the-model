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
        assert len(request.options) == 2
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
