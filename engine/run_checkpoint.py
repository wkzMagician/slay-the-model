"""Write and retire the checkpoint for one run."""

import pickle
from pathlib import Path
from typing import TYPE_CHECKING

from utils.atomic_file import atomic_write

if TYPE_CHECKING:
    from engine.game_state import GameState


CHECKPOINT_DIR = Path(__file__).resolve().parent.parent / "saves"


def checkpoint_path(state: "GameState") -> Path:
    return CHECKPOINT_DIR / f"{state.checkpoint_id.hex}.pkl"


def save_checkpoint(state: "GameState") -> Path:
    path = checkpoint_path(state)
    atomic_write(path, lambda stream: pickle.dump(state, stream))
    return path


def retire_checkpoint(state: "GameState") -> None:
    checkpoint_path(state).unlink(missing_ok=True)
