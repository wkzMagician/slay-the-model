import localization
import pytest

from actions.combat import ApplyPowerAction
from enemies.act3.spire_growth import SpireGrowth
from engine.game_state import game_state
from engine.random_streams import StreamRandom
from player.player import Player
from powers.definitions.artifact import ArtifactPower
from powers.definitions.constricted import ConstrictedPower
from tests.test_combat_utils import create_test_helper


def test_constricted_power_loses_hp_on_turn_end():
    player = Player(max_hp=50)
    player.hp = 40
    power = ConstrictedPower(amount=10, owner=player)
    player.add_power(power)

    game_state.action_queue.clear()
    power.on_turn_end()
    game_state.execute_all_actions()

    assert player.hp == 30


def test_apply_power_action_resolves_constricted_alias():
    game_state.player = Player(max_hp=50)

    ApplyPowerAction('constricted', game_state.player, amount=10, duration=-1).execute()

    power = game_state.player.get_power('Constricted')
    assert power is not None
    assert power.amount == 10


@pytest.mark.parametrize(("ascension", "amount"), [(0, 10), (16, 10), (17, 12), (20, 12)])
def test_spire_growth_applies_persistent_constricted_in_combat(ascension, amount, monkeypatch):
    helper = create_test_helper()
    player = helper.create_player(hp=100, max_hp=100)
    game_state.ascension = ascension
    monkeypatch.setitem(game_state.random_streams.streams, "ai", StreamRandom(81))
    enemy = SpireGrowth()
    combat = helper.start_combat([enemy], floor=39)
    game_state.drive_actions()
    assert enemy.current_intention is enemy.intentions["Constrict"]

    for language, name, description in (
        ("en", "Spire Growth", f"Apply {amount} Constricted."),
        ("zh", "塔内增生组织", f"对你施加 {amount} 层缠绕。"),
    ):
        monkeypatch.setattr(localization, "current_language", language)
        assert enemy.local("name").resolve() == name
        assert enemy.current_intention.description.resolve() == description

    assert combat.execute_enemy_phase() is None
    power = player.get_power("Constricted")
    assert power is not None and (power.amount, power.duration) == (amount, -1)
    assert player.hp == 100

    for turn in range(1, 4):
        assert combat._end_player_phase() is None
        assert player.hp == 100 - turn * amount
        assert player.get_power("Constricted") is power and power.duration == -1


def test_spire_growth_constricted_can_be_prevented_by_artifact():
    helper = create_test_helper()
    player = helper.create_player()
    game_state.ascension = 17
    enemy = SpireGrowth()
    combat = helper.start_combat([enemy])
    game_state.drive_actions()
    player.add_power(ArtifactPower(amount=1))

    assert combat.execute_enemy_phase() is None
    assert not player.has_power("Constricted")
    assert not player.has_power("Artifact")
