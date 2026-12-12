"""Actual original Madness and Discovery updates with prepared UI state."""
import gzip
import json
from pathlib import Path
from typing import cast

import pytest

from actions.display import InputRequestAction
from cards.base import Card
from cards.colorless.discovery import Discovery
from cards.colorless.madness import Madness
from engine.card_pools import original_id
from engine.game_state import game_state
from engine.random_streams import StreamRandom, get_rng
from tests.test_special_card_reference import trace_rng
from potions.global_potions import AttackPotion, ColorlessPotion, PowerPotion, SkillPotion
from relics.global_relics.boss import SacredBark

FIXTURE = Path(__file__).parent / "fixtures/combat_choice_reference.json.gz"
ROWS = json.loads(gzip.decompress(FIXTURE.read_bytes()))
COLORS = {"RED": "ironclad", "GREEN": "silent", "BLUE": "defect", "PURPLE": "watcher"}
POTIONS = {"ATTACK": AttackPotion, "SKILL": SkillPotion, "POWER": PowerPotion, "COLORLESS": ColorlessPotion}


@pytest.mark.parametrize("row", ROWS)
def test_actual_original_combat_choice(row, monkeypatch):
    rng = cast(StreamRandom, get_rng("card_random"))
    rng.seed(int(row["seed"]))
    calls = trace_rng(rng, monkeypatch)
    if row["kind"] == "madness":
        hand = []
        for value in row["hand"]:
            card = Card(base_cost=value["cost"])
            card.cost_until_end_of_turn = value["turn"]
            card.cost_until_played = 0 if value["free"] else None
            hand.append(card)
        game_state.player.card_manager.piles["hand"] = hand
        Madness().on_play()
        after = [
            [card._cost,
             card._cost if card.cost_until_end_of_turn is None else card.cost_until_end_of_turn,
             card.cost_until_played is not None]
            for card in hand
        ]
        assert after == row["after"]
        assert (calls[-1][-1] if calls else None) == row["target"]
        if row["target"] is not None:
            assert hand[row["target"]].cost_until_end_of_turn == 0
    else:
        game_state.player.namespace = COLORS[row["color"]]
        cast(StreamRandom, get_rng("card")).seed(int(row["seed"]) + 1)
        if row["variant"] == "default":
            Discovery().on_play()
        else:
            if row["copies"] == 2:
                game_state.player.relics.append(SacredBark())
            POTIONS[row["variant"]]().on_use([])
        game_state.action_queue.execute_next()
        request = cast(InputRequestAction, game_state.action_queue.peek_next())
        assert request.must_select is not row["skippable"]
        assert request.max_select == 1
        assert [original_id(option.actions[0].card) for option in request.options] == row["cards"]
    assert calls == row["calls"]
    state = rng.export_state()
    assert {key: state[key] for key in row["state"]} == row["state"]
    if row["kind"] == "discovery":
        manager = game_state.player.card_manager
        add_to_pile = manager.add_to_pile
        receipts = []

        def record_receipt(*args, **kwargs):
            state = rng.export_state()
            receipts.append({key: state[key] for key in row["receipt_state"]})
            return add_to_pile(*args, **kwargs)

        monkeypatch.setattr(manager, "add_to_pile", record_receipt)
        game_state.config.mode = "debug"
        monkeypatch.setattr(game_state, "_resolve_debug_selection", lambda _: [] if row["skip"] else [0])
        game_state.drive_actions()
        assert receipts == [row["receipt_state"]] * len(row["hand"])
        assert [original_id(card) for card in game_state.player.card_manager.get_pile("hand")] == row["hand"]
        state = rng.export_state()
        assert {key: state[key] for key in row["end_state"]} == row["end_state"]
        assert rng.random_int(0, 2) == row["next_target"]
