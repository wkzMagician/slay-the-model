import pytest

from actions.base import LambdaAction
from actions.combat import StartFightAction
from actions.reward import AddPotionAction, AddRandomPotionAction
from enemies.act1.cultist import Cultist
from engine.combat import Combat
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from potions.base import Potion
from relics.global_relics.boss import Sozu
from relics.global_relics.uncommon import WhiteBeastStatue
from utils.result_types import GameTerminalState


@pytest.mark.parametrize(("policy", "reward_count", "show_reward", "chance_change"), [
    ("claim", 2, True, -10),
    ("leave", 2, True, -10),
    ("full", 2, True, -10),
    ("sozu", 2, True, -10),
    ("hidden", 0, False, -10),
    ("capped", 4, True, 10),
    ("miss", 2, True, 10),
])
def test_event_victory_roll_and_claim(monkeypatch, policy, reward_count, show_reward, chance_change):
    player = game_state.player
    player.relics[:] = [] if policy == "miss" else [WhiteBeastStatue()]
    if policy == "sozu":
        player.relics.append(Sozu())
    if policy == "full":
        for _ in range(player.potion_limit):
            potion = AddRandomPotionAction(player.character).draw()
            assert potion is not None
            assert player.potions.append(potion)
    game_state.potion_drop_chance = 0 if policy == "miss" else 40
    chance_before = game_state.potion_drop_chance
    rng = game_state.random_streams["potion"]
    reference = StreamRandom(42)
    rng.restore_state(reference.export_state())
    reference.randint(0, 99)
    offers: list[Potion] = []
    draws: list[Potion | None] = []
    callbacks = []
    original_draw = AddRandomPotionAction.draw

    def observe_draw(action):
        assert rng.export_state() == reference.export_state()
        potion = original_draw(action)
        reference.restore_state(rng.export_state())
        draws.append(potion)
        return potion

    def select(request):
        assert request.title.key == "ui.potion_rewards_title"
        action = request.options[0].actions[0]
        assert isinstance(action, AddPotionAction)
        offers.append(action.potion)
        if policy == "full" and len(offers) == 1:
            assert not request.options[0].enabled
            return [2]
        assert request.options[0].enabled
        return [1 if policy == "leave" else 0]

    monkeypatch.setattr(AddRandomPotionAction, "draw", observe_draw)
    monkeypatch.setattr(Combat, "start", lambda self: GameTerminalState.COMBAT_WIN)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    StartFightAction(
        [Cultist()],
        pre_potion_reward_count=reward_count,
        show_potion_reward=show_reward,
        victory_actions=[LambdaAction(lambda: callbacks.append("win"))],
    ).execute()
    game_state.drive_actions()

    assert callbacks == ["win"]
    assert game_state.potion_drop_chance == chance_before + chance_change
    assert len(draws) == int(chance_change == -10)
    assert offers == draws * {"claim": 1, "full": 2, "sozu": 1, "leave": 1}.get(policy, 0)
    if policy in ("claim", "full"):
        assert player.potions[-1] is offers[0]
    else:
        assert not player.potions
    assert rng.export_state() == reference.export_state()


@pytest.mark.parametrize("terminal", [GameTerminalState.COMBAT_ESCAPE, GameTerminalState.GAME_LOSE])
def test_event_cleanup_without_victory_does_not_roll_potion(monkeypatch, terminal):
    rng = game_state.random_streams["potion"]
    before = rng.export_state(), game_state.potion_drop_chance
    monkeypatch.setattr(Combat, "start", lambda self: terminal)
    StartFightAction([Cultist()], pre_potion_reward_count=2).execute()

    assert (rng.export_state(), game_state.potion_drop_chance) == before
