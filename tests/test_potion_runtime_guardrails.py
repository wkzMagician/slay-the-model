from cards.ironclad.strike import Strike
from cards.silent.eviscerate import Eviscerate
from engine.random_streams import get_rng
from potions.global_potions import LiquidMemories, SneckoOil
from tests.test_combat_utils import CombatTestHelper


def test_snecko_oil_sets_combat_and_turn_cost_for_changed_rolls(monkeypatch):
    helper = CombatTestHelper()
    player = helper.create_player()
    helper.start_combat([])

    first = Eviscerate()
    second = Strike()
    helper.add_card_to_hand(first)
    helper.add_card_to_hand(second)
    monkeypatch.setattr(get_rng("card_random"), "randint", lambda _low, _high: 0)

    potion = SneckoOil()
    potion.on_use([])
    helper.game_state.drive_actions()

    assert first._cost == first.cost_until_end_of_turn == 0
    assert second._cost == second.cost_until_end_of_turn == 0


def test_liquid_memories_automatically_returns_the_only_discarded_card():
    helper = CombatTestHelper()
    player = helper.create_player()
    helper.start_combat([])

    discarded = Strike()
    helper.add_card_to_discard_pile(discarded)

    potion = LiquidMemories()
    potion.on_use([])

    helper.game_state.drive_actions()
    assert player.card_manager.get_pile("hand") == [discarded]
    assert discarded.cost == 0
