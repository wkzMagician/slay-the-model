"""Masked Bandits through the event room, enemy turns and optional rewards."""
from typing import cast

import pytest

from actions.combat import PlayCardAction, StartFightAction, UsePotionAction
from actions.card_choice import ShowCardRewardAction
from actions.reward import AddGoldAction, AddRelicAction
from actions.room_rewards import ClaimRoomRewardAction
from cards.ironclad.immolate import Immolate
from enemies.act2.masked_bandits import Bear, Pointy, Romeo
from engine.combat import Combat
from engine.game_state import game_state
from engine.random_streams import StreamRandom, get_rng
from events.masked_bandits import MaskedBandits
from localization import set_language
from potions.global_potions import SmokeBomb
from relics.global_relics.event import RedMask
from tests.test_designer_joust_protocol import choose, next_menu, open_event
from tests.test_combat_game_exit import exit_on_first_request
from utils.result_types import GameTerminalState


@pytest.mark.parametrize("ascension", [0, 1, 2, 6, 7, 16, 17, 20])
@pytest.mark.parametrize("language", ["en", "zh"])
def test_bandit_formation_and_six_turn_cycle(ascension, language):
    game_state.ascension = ascension
    set_language(language)
    player = game_state.player
    player.max_hp = player.hp = 1000
    hp_rng = game_state.random_streams["monster_hp"]
    hp_rng.seed(91)
    reference = StreamRandom(91)
    bandits = [Pointy(), Romeo(), Bear()]
    hp_bounds = [(34, 34), (37, 41), (40, 44)] if ascension >= 7 else [(30, 30), (35, 39), (38, 42)]
    assert [e.hp for e in bandits] == [reference.randint(*bounds) for bounds in hp_bounds]
    assert hp_rng.export_state() == reference.export_state()
    assert [e.formation_position for e in bandits] == [-320, -75, 150]
    assert [str(e.name) for e in bandits] == (["尖尖", "罗密欧", "熊"] if language == "zh" else ["Pointy", "Romeo", "Bear"])
    ai = game_state.random_streams["ai"]
    start = ai.counter
    Combat(bandits)._init_combat()
    game_state.drive_actions()
    assert ai.counter == start + 3
    slashes = (["mock", "agonizing_slash", "cross_slash", "cross_slash", "agonizing_slash", "cross_slash"]
               if ascension >= 17 else ["mock", "agonizing_slash", "cross_slash", "agonizing_slash", "cross_slash", "agonizing_slash"])
    for turn, slash in enumerate(slashes):
        expected_moves = ["double_stab", slash, ["bear_hug", "lunge", "maul", "lunge", "maul", "lunge"][turn]]
        for enemy, move in zip(bandits, expected_moves):
            intent = enemy.current_intention
            assert intent.name == move
            assert "{" not in str(intent.description) and str(intent.description) != move
            before = player.hp
            enemy.block = 0
            enemy.execute_intention()
            game_state.drive_actions()
            high = ascension >= 2
            damage = {"double_stab": 12 if high else 10, "mock": 0, "agonizing_slash": 12 if high else 10,
                      "cross_slash": 17 if high else 15, "bear_hug": 0, "lunge": 10 if high else 9, "maul": 20 if high else 18}
            assert before - player.hp == damage[move]
            if move == "bear_hug":
                dexterity = player.get_power("Dexterity")
                assert dexterity is not None and dexterity.amount == (-4 if ascension >= 17 else -2)
            if move == "agonizing_slash":
                weak = player.get_power("Weak")
                assert weak is not None and weak.duration == (3 if ascension >= 17 else 2)
                player.remove_power(weak)
            assert enemy.block == (9 if move == "lunge" else 0)
            enemy.advance_intention_after_turn(1)
    assert ai.counter == start + 3


@pytest.mark.parametrize("gold", [0, 200])
def test_paying_ends_event_without_combat_or_reward_roll(gold):
    player = game_state.player
    player.gold = gold
    initial = get_rng("misc").getstate()
    room = open_event(MaskedBandits())
    menu = next_menu()
    choose(0)
    assert game_state.drive_actions() is None and room.should_leave
    menu.options[1].actions[0].execute()
    assert game_state.action_queue.is_empty() and game_state.current_combat is None
    assert player.gold == 0 and get_rng("misc").getstate() == initial
    assert not any(isinstance(item, RedMask) for item in player.relics)


def test_exit_from_bandit_combat_propagates_to_game_loop(monkeypatch):
    room = open_event(MaskedBandits())
    choose(1)
    requests = exit_on_first_request(game_state, monkeypatch)
    assert game_state.drive_actions() == GameTerminalState.GAME_EXIT
    assert len(requests) == 1 and not room.should_leave
    assert not any(isinstance(item, RedMask) for item in game_state.player.relics)


@pytest.mark.parametrize("outcome", ["take", "gold_only", "mask_only", "leave", "duplicate", "death", "escape"])
@pytest.mark.parametrize("daily", [False, True])
def test_event_combat_settles_only_selected_victory_rewards(outcome, daily, monkeypatch):
    player = game_state.player
    player.namespace = "ironclad"
    player.deck = [Immolate() for _ in range(5)]
    player.max_hp = 80
    player.hp = 1 if outcome == "death" else 80
    player.relics = [RedMask()] if outcome == "duplicate" else []
    if outcome == "escape":
        player.potions.append(SmokeBomb())
    game_state.config.daily_run = daily
    rng = game_state.random_streams["misc"]
    rng.seed(73)
    reference = StreamRandom(73)
    gold = player.gold
    room = open_event(MaskedBandits())
    menu = next_menu()
    fight_choice = menu.options[1].actions[0]
    choose(1)
    game_state.action_queue.execute_next()
    fight = cast(StartFightAction, game_state.action_queue.peek_next())
    assert isinstance(fight, StartFightAction)
    assert not room.should_leave
    expected_gold = reference.randint(0, 30) if daily else reference.randint(25, 35)
    assert rng.export_state() == reference.export_state()
    assert [type(e) for e in fight.enemies] == [Pointy, Romeo, Bear]
    fight_choice.execute()
    assert game_state.action_queue.queue == [fight]
    seen_rewards = []
    take_gold = outcome in ("take", "gold_only", "duplicate")
    take_relic = outcome in ("take", "mask_only", "duplicate")

    def decide(request):
        if getattr(request.title, "key", None) == "ui.room_rewards_title":
            assert not room.should_leave
            claims = [(i, o.actions[0].claim) for i, o in enumerate(request.options)
                      if isinstance(o.actions[0], ClaimRoomRewardAction)]
            seen_rewards.append([a for _, a in claims])
            for i, claim in claims:
                if (take_gold and isinstance(claim, AddGoldAction)) or (take_relic and isinstance(claim, AddRelicAction)):
                    return [i]
            return [next(i for i, o in enumerate(request.options) if getattr(o.name, "key", None) == "ui.leave_room_rewards")]
        if outcome == "escape":
            for i, option in enumerate(request.options):
                if any(isinstance(a, UsePotionAction) for a in option.actions):
                    return [i]
        for i, option in enumerate(request.options):
            if any(isinstance(a, PlayCardAction) for a in option.actions):
                return [i]
        return [0]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", decide)
    result = game_state.drive_actions()
    if outcome == "death":
        assert result == GameTerminalState.GAME_LOSE and player.hp == 0
    else:
        assert result is None and room.should_leave
    if outcome in ("death", "escape"):
        assert not seen_rewards
    else:
        assert any(isinstance(a, ShowCardRewardAction) for a in seen_rewards[0])
        assert any(isinstance(a, AddGoldAction) and a.amount == expected_gold for a in seen_rewards[0])
        assert [a.relic.idstr for a in seen_rewards[0] if isinstance(a, AddRelicAction)] == [
            "Circlet" if outcome == "duplicate" else "RedMask"]
    assert player.gold == gold + (expected_gold if take_gold else 0)
    expected_relics = ["RedMask"] if take_relic else []
    if outcome == "duplicate":
        expected_relics.append("Circlet")
    assert [getattr(item, "idstr") for item in player.relics] == expected_relics
