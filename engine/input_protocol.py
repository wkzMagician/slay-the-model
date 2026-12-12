from dataclasses import dataclass, field
from typing import Dict, List, TYPE_CHECKING

from utils.option import Option
from localization import LocalStr

if TYPE_CHECKING:
    from actions.base import Action


@dataclass
class InputRequest:
    """Declarative description of a user or AI decision point."""

    title: object = None
    options: List[Option] = field(default_factory=list)
    max_select: int = 1
    must_select: bool = True
    context: Dict = field(default_factory=dict)
    request_type: str = "selection"
    allow_menu: bool = True


@dataclass
class InputSubmission:
    """Concrete action payload produced after resolving an InputRequest."""

    actions: List["Action"] = field(default_factory=list)


def abandon_confirmation(run_id: str, *, cancel_actions: List["Action"], confirm_actions: List["Action"]) -> InputRequest:
    return InputRequest(
        title=LocalStr("ui.confirm_abandon_run", run_id=run_id),
        options=[
            Option(LocalStr("ui.cancel"), cancel_actions, commands=["cancel", "back"]),
            Option(LocalStr("ui.abandon_run"), confirm_actions, commands=["abandon"]),
        ],
        request_type="confirmation",
        allow_menu=False,
    )
