"""Local checkpoints for individual simulator runs."""

import io
import pickle
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from utils.atomic_file import atomic_write

if TYPE_CHECKING:
    from engine.game_state import GameState


CHECKPOINT_DIR = Path(__file__).resolve().parent.parent / "saves"


class CheckpointError(ValueError):
    """A requested checkpoint could not be used."""


class _CheckpointReader(pickle.Unpickler):
    """Resolve game data classes and the map's named encounter factories."""
    def find_class(self, module, name):
        if (module, name) in {("random", "Random"), ("uuid", "UUID")}:
            return super().find_class(module, name)
        if module == "map.encounter_pool" and name.isidentifier() and name.startswith("_create_"):
            return super().find_class(module, name)
        if module.partition(".")[0] in {
            "actions", "cards", "config", "enemies", "engine", "entities", "events", "localization",
            "map", "orbs", "player", "potions", "powers", "relics", "rooms", "utils",
        } and name.isidentifier():
            cls = super().find_class(module, name)
            if isinstance(cls, type) and cls.__module__ == module:
                return cls
        raise pickle.UnpicklingError(f"Unsupported checkpoint type {module}.{name}")


def checkpoint_path(state: "GameState") -> Path:
    return CHECKPOINT_DIR / f"{state.checkpoint_id.hex}.pkl"


def save_checkpoint(state: "GameState") -> Path:
    path = checkpoint_path(state)
    snapshot = getattr(state, "_checkpoint_bytes", None)
    if snapshot is None:
        atomic_write(path, lambda stream: pickle.dump(state, stream))
    else:
        atomic_write(path, lambda stream: stream.write(snapshot))
    return path


def save_boundary(state: "GameState", phase: str) -> None:
    """Capture before the decision, so manual saves can reuse a playable boundary."""
    from engine.runtime_events import emit_text

    previous_phase = getattr(state, "checkpoint_phase", None)
    try:
        state.checkpoint_phase = phase
        state._checkpoint_bytes = pickle.dumps(state)
    except (pickle.PickleError, AttributeError, TypeError) as error:
        state.checkpoint_phase = previous_phase
        emit_text(f"Could not save the checkpoint: {error}")
        return
    try:
        save_checkpoint(state)
    except OSError as error:
        emit_text(f"Could not save the checkpoint: {error}")


def list_checkpoints() -> list[Path]:
    """Newest first, including earlier per-run saves and excluding temporary files."""
    files = []
    for path in CHECKPOINT_DIR.glob("*.pkl"):
        if len(path.stem) != 32 or any(c not in "0123456789abcdef" for c in path.stem):
            continue
        try:
            if not path.is_symlink() and path.is_file():
                files.append((path.stat().st_mtime_ns, path))
        except FileNotFoundError:
            continue
    return [path for _, path in sorted(files, reverse=True)]


def _legacy_phase(state: "GameState") -> str:
    """Older auto-saves contain the generated room before init/enter runs."""
    room = state.current_room
    if room is None:
        if getattr(state, "map_manager", None) is None:
            return "init_act"
        return "neo_room" if state.current_act == 1 else "select_room"
    if getattr(state, "map_manager", None) is not None:
        if getattr(room, "_entered", None) is False and not room.should_leave:
            return "select_room"
        if (not hasattr(room, "_entered") and not room.should_leave and room.room_type is not None
                and not any(getattr(room, field, None) for field in
                            ("combat", "triggered_event", "items", "chest_type"))):
            return "enter_room"
    raise CheckpointError("This older in-room save has no resumable decision boundary.")


def load_checkpoint(state: "GameState", run_id: str) -> str:
    """Restore a game-created local save into the singleton used by actions."""
    from engine.game_state import GameState
    from localization import set_language
    from rooms.victory import VictoryRoom

    if run_id == "latest":
        files = list_checkpoints()
        if not files:
            raise CheckpointError("No saved runs.")
        path = files[0]
    else:
        try:
            path = CHECKPOINT_DIR / f"{UUID(run_id).hex}.pkl"
        except ValueError as error:
            raise CheckpointError("Expected a run ID from the saves directory.") from error
    if path.is_symlink():
        raise CheckpointError("Expected a local checkpoint file.")
    try:
        snapshot = path.read_bytes()
        restored = _CheckpointReader(io.BytesIO(snapshot)).load()
    except (OSError, EOFError, ValueError, TypeError, AttributeError, ImportError, pickle.PickleError) as error:
        raise CheckpointError(f"Could not read {path.name}: {error}") from error
    if (not isinstance(restored, GameState) or getattr(restored.checkpoint_id, "hex", None) != path.stem
            or not all(hasattr(restored, key) for key in ("config", "random_streams", "player", "current_act"))):
        raise CheckpointError("The file does not match this run.")
    phase = getattr(restored, "checkpoint_phase", None) or _legacy_phase(restored)
    if phase not in ("init_act", "neo_room", "select_room", "enter_room"):
        raise CheckpointError("Unknown checkpoint phase.")
    if phase != "init_act" and getattr(restored, "map_manager", None) is None:
        raise CheckpointError("The checkpoint is missing its map.")
    if phase == "enter_room" and restored.current_room is None:
        raise CheckpointError("The checkpoint is missing its room.")

    # Older entry checkpoints advanced the chapter on entering its final room.
    room = restored.current_room
    if phase == "enter_room" and (getattr(room, "is_boss", False) or isinstance(room, VictoryRoom)):
        restored.set_floor_from_map_row(restored.map_manager.act_id, restored.map_manager.map_data.current_floor)

    # Input mode, language and API credentials belong to this launch.
    restored.config.debug = {**state.config.debug, "god_mode": restored.config.debug.get("god_mode", False)}
    for key in ("mode", "language", "ai", "human", "auto_select", "select_overflow"):
        setattr(restored.config, key, getattr(state.config, key))
    restored.decision_engine = state.decision_engine
    restored.runtime_context.game_state = state
    restored._checkpoint_bytes = snapshot
    restored.checkpoint_phase = phase
    vars(state).clear()
    vars(state).update(vars(restored))
    set_language(state.config.language)
    return phase


def retire_checkpoint(state: "GameState") -> None:
    checkpoint_path(state).unlink(missing_ok=True)


def abandon_checkpoint(run_id: UUID) -> bool:
    """Remove only this run. Let the caller continue playing if removal fails."""
    from engine.runtime_events import emit_text
    from engine.runtime_presenter import flush_runtime_events
    from localization import t

    try:
        (CHECKPOINT_DIR / f"{run_id.hex}.pkl").unlink(missing_ok=True)
    except OSError as error:
        emit_text(t("ui.abandon_failed", error=error))
        flush_runtime_events()
        return False
    return True
