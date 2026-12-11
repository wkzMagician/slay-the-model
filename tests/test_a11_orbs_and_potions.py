"""A11 regressions for orb identity, X-cost boundaries and potion entry points."""

from typing import cast

import pytest

from actions.combat import LoseHPAction, UsePotionAction
from actions.display import InputRequestAction
from actions.reward import AddPotionAction, AddRelicAction
from cards.colorless.expunger import Expunger
from cards.defect.chill import Chill
from cards.defect.multi_cast import MultiCast
from cards.defect.recursion import Recursion
from cards.ironclad.defend import Defend
from cards.ironclad.strike import Strike
from cards.watcher.conjure_blade import ConjureBlade
from enemies.act1.cultist import Cultist
from enemies.act1.slime_boss import SlimeBoss
from engine.combat import Combat
from engine.game_state import game_state
from engine.messages import CardPlayedMessage, DamageResolvedMessage, PotionUsedMessage
from engine.random_streams import StreamRandom, get_rng
from events.we_meet_again import WeMeetAgain
from orbs.dark import DarkOrb
from orbs.frost import FrostOrb
from potions.defect import EssenceOfDarkness, PotionOfCapacity
from potions.global_potions import DistilledChaos, EntropicBrew, FirePotion, SmokeBomb
from powers.definitions.back_attack import BackAttackPower
from powers.definitions.surrounded import SurroundedPower
from relics.character.defect import EmotionChip, GoldPlatedCables, Inserter
from relics.global_relics.boss import SacredBark
from relics.global_relics.shop import ChemicalX
from rooms.event import EventRoom
from tests.test_a04_power_lifecycle import run, start_turn, use
from tests.test_a05_block_and_cleanup import observe_messages, play_from_empty_hand
from tests.test_combat_choice_protocols import prepare
from utils.option import Option
from utils.result_types import GameTerminalState
from utils.types import CombatType


@pytest.mark.parametrize("upgraded", [False, True])
def test_recursion_evokes_and_rechannels_the_same_dark_orb(upgraded):
    player, combat = prepare("defect")
    manager = player.orb_manager
    dark, frost = DarkOrb(), FrostOrb()
    dark.charge = 42
    manager.orbs.extend([dark, frost])
    enemy = combat.enemies[0]
    before = enemy.hp
    play_from_empty_hand(Recursion(), upgraded=upgraded)
    assert enemy.hp == before - 42
    assert manager.orbs == [frost, dark]
    assert dark.charge == 42
    assert combat.combat_state.orb_history == {"Dark": 1}
    assert player.energy == (10 if upgraded else 9)


@pytest.mark.parametrize("energy,upgraded,chemical", [
    (0, False, False), (0, True, False), (0, False, True), (2, False, False), (2, True, True),
])
def test_multicast_only_removes_the_orb_when_it_evokes(energy, upgraded, chemical):
    player, _ = prepare("defect")
    first, second = FrostOrb(), FrostOrb()
    player.orb_manager.orbs.extend([first, second])
    player.energy = energy
    if chemical:
        player.relics.append(ChemicalX())
    play_from_empty_hand(MultiCast(), upgraded=upgraded)
    count = energy + int(upgraded) + (2 if chemical else 0)
    assert player.block == 5 * count
    assert player.orb_manager.orbs == ([second] if count else [first, second])
    assert player.energy == 0


@pytest.mark.parametrize("upgraded", [False, True])
@pytest.mark.parametrize("enemy_dead", [False, True])
def test_chill_counts_only_living_enemies(upgraded, enemy_dead):
    player, combat = prepare("defect")
    enemy = Cultist()
    combat.add_enemy(enemy)
    if enemy_dead:
        run(LoseHPAction(amount=enemy.hp, target=enemy))
    play_from_empty_hand(Chill(), upgraded=upgraded)
    assert len(player.orb_manager.orbs) == 2 - int(enemy_dead)
    assert all(isinstance(orb, FrostOrb) for orb in player.orb_manager.orbs)


def test_chill_counts_survivors_when_distilled_chaos_kills_an_enemy_first(monkeypatch):
    player, combat = prepare("defect")
    victim = combat.enemies[0]
    victim.hp = 1
    combat.add_enemy(Cultist())
    cast(StreamRandom, get_rng("card_random")).seed(0)
    cards = [Defend(), Chill(), Strike()]
    player.card_manager.piles["draw_pile"] = cards.copy()
    messages = observe_messages(monkeypatch)
    use(DistilledChaos(), player)
    assert victim.is_dead()
    assert [m.card for m in messages if isinstance(m, CardPlayedMessage)] == list(reversed(cards))
    assert [type(orb) for orb in player.orb_manager.orbs] == [FrostOrb]


@pytest.mark.parametrize("energy,conjure_upgraded,chemical", [
    (0, False, False), (0, True, False), (0, False, True), (3, False, False),
])
@pytest.mark.parametrize("expunger_upgraded", [False, True])
def test_conjure_blade_preserves_zero_hits_and_expunger_upgrade_damage(
    energy, conjure_upgraded, chemical, expunger_upgraded, monkeypatch,
):
    player, combat = prepare("watcher")
    combat.enemies[0].max_hp = 150
    combat.enemies[0].hp = 150
    player.energy = energy
    if chemical:
        player.relics.append(ChemicalX())
    play_from_empty_hand(ConjureBlade(), upgraded=conjure_upgraded)
    assert player.energy == 0
    draw_pile = player.card_manager.get_pile("draw_pile")
    assert len(draw_pile) == 1
    generated = draw_pile.pop()
    assert isinstance(generated, Expunger)
    expunger = cast(Expunger, generated)
    hits = energy + int(conjure_upgraded) + (2 if chemical else 0)
    assert expunger.hits == hits
    messages = observe_messages(monkeypatch)
    player.energy = 1
    play_from_empty_hand(expunger, upgraded=expunger_upgraded)
    assert [m.hp_lost for m in messages if isinstance(m, DamageResolvedMessage) and m.card is expunger] == [
        15 if expunger_upgraded else 9
    ] * hits
    assert player.card_manager.get_card_location(expunger) == "discard_pile"


@pytest.mark.parametrize("bark", [False, True])
@pytest.mark.parametrize("slots,existing", [(0, 0), (2, 0), (2, 2)])
def test_essence_of_darkness_counts_slot_capacity_and_evokes_overflow(bark, slots, existing):
    player, combat = prepare("defect")
    manager = player.orb_manager
    manager.max_orb_slots = slots
    manager.orbs.extend(DarkOrb() for _ in range(existing))
    if bark:
        player.relics.append(SacredBark())
    enemy = combat.enemies[0]
    before = enemy.hp
    use(EssenceOfDarkness(), player)
    generated = slots * (2 if bark else 1)
    assert combat.combat_state.orb_history.get("Dark", 0) == generated
    assert len(manager.orbs) == slots
    assert all(isinstance(orb, DarkOrb) for orb in manager.orbs)
    assert enemy.hp == before - 6 * max(0, existing + generated - slots)


@pytest.mark.parametrize("bark", [False, True])
@pytest.mark.parametrize("slots", [3, 9])
def test_capacity_potion_grants_two_slots_and_respects_limit(bark, slots):
    player, _ = prepare("defect")
    player.orb_manager.max_orb_slots = slots
    if bark:
        player.relics.append(SacredBark())
    potion = PotionOfCapacity()
    expected = 4 if bark else 2
    assert potion.amount == expected
    use(potion, player)
    assert player.orb_manager.max_orb_slots == min(10, slots + expected)


@pytest.mark.parametrize("cables", [False, True])
@pytest.mark.parametrize("lost_hp", [False, True])
def test_emotion_chip_passive_order_puts_cables_last_and_consumes_hp_flag(cables, lost_hp, monkeypatch):
    player, combat = prepare("defect")
    player.relics.append(EmotionChip())
    if cables:
        player.relics.append(GoldPlatedCables())
    dark, frost = DarkOrb(), FrostOrb()
    player.orb_manager.orbs.extend([dark, frost])
    order = []
    for orb, name in [(dark, "dark"), (frost, "frost")]:
        original = orb.on_passive

        def record(original=original, name=name):
            order.append(name)
            original()

        monkeypatch.setattr(orb, "on_passive", record)
    if lost_hp:
        run(LoseHPAction(amount=1, target=player))
    start_turn(combat)
    assert order == (["dark", "frost"] + (["dark"] if cables else []) if lost_hp else [])
    assert dark.charge == 6 + (6 * (1 + int(cables)) if lost_hp else 0)
    assert player.block == (2 if lost_hp else 0)
    order.clear()
    start_turn(combat)
    assert order == []


@pytest.mark.parametrize("first_turns", [1, 2])
def test_inserter_counts_player_turns_across_combats(first_turns):
    player, first = prepare("defect")
    relic = Inserter()
    run(AddRelicAction(relic))
    base_slots = player.base_orb_slots
    for _ in range(first_turns):
        start_turn(first)
    assert player.orb_manager.max_orb_slots == base_slots + first_turns // 2
    first.combat_ended = True
    second = Combat([Cultist()])
    second._init_combat()
    assert game_state.drive_actions() is None
    assert player.orb_manager.max_orb_slots == base_slots
    start_turn(second)
    assert player.orb_manager.max_orb_slots == base_slots + first_turns % 2
    assert relic.counter_value() == (first_turns + 1) % 2


@pytest.mark.parametrize("guard,room_type,allowed", [
    ("ordinary", CombatType.NORMAL, True),
    ("surrounded_only", CombatType.ELITE, True),
    ("ordinary", CombatType.BOSS, True),
    ("back_attack", CombatType.NORMAL, False),
    ("boss", CombatType.NORMAL, False),
    ("event_lock", CombatType.NORMAL, False),
])
def test_smoke_bomb_checks_enemy_traits_in_menu_and_on_use(guard, room_type, allowed, monkeypatch):
    player, combat = prepare()
    combat.combat_type = room_type
    potion = SmokeBomb()
    player.potions.append(potion)
    if guard == "back_attack":
        enemy = combat.enemies[0]
        enemy.add_power(BackAttackPower(owner=enemy))
    elif guard == "surrounded_only":
        player.add_power(SurroundedPower(owner=player))
    elif guard == "boss":
        combat.add_enemy(SlimeBoss())
    elif guard == "event_lock":
        potion.event_locked = True
    combat._build_player_action()
    request = next(cast(InputRequestAction, action).request for action in game_state.action_queue.queue
                   if isinstance(action, InputRequestAction))
    offered = [action for option in request.options for action in option.actions
               if isinstance(action, UsePotionAction) and action.potion is potion]
    game_state.action_queue.clear()
    assert len(offered) == int(allowed)
    messages = observe_messages(monkeypatch)
    game_state.add_action(offered[0] if allowed else UsePotionAction(potion, target=player))
    assert game_state.drive_actions() is (GameTerminalState.COMBAT_ESCAPE if allowed else None)
    assert (potion in player.potions) is not allowed
    assert [m.potion for m in messages if isinstance(m, PotionUsedMessage)] == ([potion] if allowed else [])


@pytest.mark.parametrize("bark", [False, True])
@pytest.mark.parametrize("occupied", [0, 2])
def test_entropic_brew_uses_noncombat_menu_and_obtains_only_missing_potions(bark, occupied, monkeypatch):
    player, _ = prepare("defect")
    game_state.combat = None
    game_state.current_room = None
    player.potion_limit = 3
    brew = EntropicBrew()
    held = [FirePotion() for _ in range(occupied)]
    player.potions.extend([brew, *held])
    if bark:
        player.relics.append(SacredBark())
    received = []
    menus = []
    execute = AddPotionAction.execute

    def receipt(action):
        execute(action)
        if action.potion in player.potions:
            received.append(action.potion)

    def choose(request):
        assert game_state.runtime_context._augment_noncombat_potion_options(request) is request
        options = [i for i, option in enumerate(request.options)
                   if any(isinstance(action, UsePotionAction) and action.potion is brew for action in option.actions)]
        menus.append(len(options))
        return options or [0]

    monkeypatch.setattr(AddPotionAction, "execute", receipt)
    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    messages = observe_messages(monkeypatch)
    run(InputRequestAction(options=[Option(name="Continue", actions=[])]))
    assert menus == [1, 0]
    assert [m.potion for m in messages if isinstance(m, PotionUsedMessage)] == [brew]
    assert len(received) == 3 - occupied
    assert list(player.potions) == [*held, *received]


def test_entropic_brew_is_unavailable_in_we_meet_again_even_if_unreserved(monkeypatch):
    player, _ = prepare()
    game_state.combat = None
    brew, payment = EntropicBrew(), FirePotion()
    player.potions.extend([brew, payment])
    room = EventRoom()
    event = WeMeetAgain()
    event.potion_option = payment
    room.selected_event = event
    game_state.current_room = room
    observed = []

    def choose(request):
        observed.append(request)
        assert not any(isinstance(action, UsePotionAction) and action.potion is brew
                       for option in request.options for action in option.actions)
        return [3]

    monkeypatch.setattr(game_state, "_resolve_debug_selection", choose)
    room.enter()
    assert game_state.drive_actions() is None and observed
    assert not brew.event_locked and brew in player.potions
    run(UsePotionAction(brew, target=player))
    assert list(player.potions) == [brew, payment]
