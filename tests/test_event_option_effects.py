from typing import cast

import pytest

from actions.display import InputRequestAction
from events.hypnotizing_mushrooms import HypnotizingColoredMushrooms
from events.the_moai_head import TheMoaiHead
from localization import resolve_text
from relics.global_relics.event import MarkOfBloom
from tests.test_combat_utils import create_test_helper
from tui.app import SelectionPanel
from utils.option import Option


def test_selection_panel_renders_option_effect_text():
    panel = SelectionPanel()

    lines = panel._build_selection_lines(
        title="Event",
        options=[Option(name="Eat", actions=[], detail="Heal 25% HP. Gain Parasite.")],
        max_select=1,
        must_select=True,
    )

    rendered = "\n".join(lines)
    assert "Heal 25% HP. Gain Parasite." in rendered


def test_hypnotizing_mushrooms_options_expose_effect_text():
    helper = create_test_helper()
    helper.create_player()
    helper.game_state.floor_in_act = 11
    helper.game_state.action_queue.clear()

    event = HypnotizingColoredMushrooms()
    event.trigger()

    menu = cast(InputRequestAction, helper.game_state.action_queue.queue[-1])
    assert isinstance(menu, InputRequestAction)

    assert getattr(menu.options[0], "detail", None) is not None
    assert getattr(menu.options[1], "detail", None) is not None


@pytest.mark.parametrize(("ascension", "maximum", "current", "bloom", "cost", "healed"), [
    (14, 84, 20, False, 11, 73),
    (15, 81, 20, False, 15, 66),
    (20, 350, 122, False, 63, 287),
    (20, 81, 3, True, 15, 3),
    (20, 1, 1, True, 0, 1),
])
def test_moai_jump_charges_maximum_hp_before_healing(ascension, maximum, current, bloom, cost, healed):
    helper = create_test_helper()
    player = helper.create_player(hp=current, max_hp=maximum)
    state = helper.game_state
    state.ascension = ascension
    if bloom:
        player.relics.append(MarkOfBloom())

    TheMoaiHead().trigger()
    menu = cast(InputRequestAction, state.action_queue.queue[-1])
    jump = menu.options[0]
    assert str(cost) in resolve_text(jump.detail)
    state.action_queue.clear()
    state.action_queue.add_actions(jump.actions)
    state.drive_actions()

    assert (player.hp, player.max_hp) == (healed, maximum - cost)
