"""A01 regressions through real relic acquisition and prepared event rooms."""
import pytest

from actions.reward import AddRelicAction
from cards.defect.defend import Defend as DefectDefend
from cards.ironclad.pommel_strike import PommelStrike
from cards.ironclad.strike import Strike
from engine.card_pools import definitions
from engine.game_state import game_state
from engine.random_streams import StreamRandom, get_rng
from events import a_note_for_yourself
from events.ancient_writing import AncientWriting
from events.augmenter import Augmenter
from events.bonfire_spirits import BonfireSpirits
from events.duplicator import Duplicator
from events.living_wall import LivingWall
from events.old_beggar import OldBeggar
from events.ominous_forge import OminousForge
from events.purifier import Purifier
from events.the_cleric import TheClericEvent
from events.transmogrifier import Transmogrifier
from events.wheel_of_change import WheelOfChange
from events.wing_statue import WingStatue
from relics.global_relics.boss import Astrolabe, EmptyCage
from relics.pools import make_relic
from rooms.event import EventRoom
from rooms.rest import RestRoom


def card(card_id):
    return definitions()[card_id].make_card()


def deck(*cards):
    player = game_state.player
    player.card_manager.piles["deck"] = list(cards)
    player.card_manager.piles["hand"] = []
    return player


def enter_event(monkeypatch, event, *answers):
    selections = iter(answers)
    requests = []

    def select(request):
        requests.append(request)
        return next(selections)

    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    room = EventRoom()
    room.selected_event = event
    game_state.current_room = room
    room.enter()
    game_state.drive_actions()
    return requests


@pytest.mark.parametrize("relic_type, count", [(Astrolabe, 3), (EmptyCage, 2)])
@pytest.mark.parametrize("eligible", [0, 1, 2, 3, 4])
def test_small_deck_relic_acquisition_filters_before_count(monkeypatch, relic_type, count, eligible):
    protected = [card(name) for name in ("Necronomicurse", "CurseOfTheBell", "AscendersBane")]
    targets = [Strike() for _ in range(eligible)]
    if targets:
        targets[0].bottled = True
    player = deck(*protected, *targets)
    requests = []

    def select(request):
        requests.append(request)
        assert request.must_select and request.max_select == count
        assert len(request.options) == eligible
        return list(range(count))

    monkeypatch.setattr(game_state, "_resolve_debug_selection", select)
    game_state.add_action(AddRelicAction(relic_type()))
    game_state.drive_actions()

    assert len(requests) == int(eligible > count)
    assert all(original in player.deck for original in protected)
    changed = min(eligible, count)
    assert all(target not in player.deck for target in targets[:changed])
    assert all(target in player.deck for target in targets[changed:])
    new_cards = [item for item in player.deck if item not in [*protected, *targets]]
    if relic_type is Astrolabe:
        assert len(new_cards) == changed
        assert all(item.upgrade_level == 1 for item in new_cards)
    else:
        assert not new_cards


@pytest.mark.parametrize("event_type, choice", [
    (LivingWall, 0), (WingStatue, 0), (Purifier, 0), (AncientWriting, 0),
    (OldBeggar, 0), (WheelOfChange, 0), (TheClericEvent, 1),
])
def test_event_removes_from_master_deck_with_empty_hand(monkeypatch, event_type, choice):
    protected = card("AscendersBane")
    target = Strike()
    player = deck(protected, target)
    player.gold = 200
    if event_type is WheelOfChange:
        seed = next(i for i in range(100) if StreamRandom(i).choice(list(range(6))) == 4)
        rng = get_rng("misc")
        assert isinstance(rng, StreamRandom)
        rng.seed(seed)
    requests = enter_event(monkeypatch, event_type(), [choice], [0])
    assert len(requests) == 2
    assert len(requests[1].options) == 1
    assert list(player.deck) == [protected]


@pytest.mark.parametrize("event_type, choice", [(LivingWall, 1), (Transmogrifier, 0), (Augmenter, 1)])
def test_event_transforms_distinct_original_permanent_cards(monkeypatch, event_type, choice):
    originals = [Strike(), Strike()] if event_type is Augmenter else [Strike()]
    protected = card("AscendersBane")
    player = deck(*originals, protected)
    requests = enter_event(monkeypatch, event_type(), [choice], list(range(len(originals))))
    assert requests[1].max_select == len(originals)
    assert len(requests[1].options) == len(originals)
    assert len(player.deck) == len(originals) + 1
    assert all(original not in player.deck for original in originals)
    assert protected in player.deck


@pytest.mark.parametrize("event_type, choice", [(LivingWall, 2), (OminousForge, 0)])
def test_event_upgrades_permanent_card_and_leaves_hand_unchanged(monkeypatch, event_type, choice):
    target, battle_card = Strike(), Strike()
    player = deck(target)
    player.card_manager.piles["hand"] = [battle_card]
    enter_event(monkeypatch, event_type(), [choice], [0])
    assert target.upgrade_level == 1
    assert battle_card.upgrade_level == 0


def test_duplicator_obtains_an_independent_unbottled_copy(monkeypatch):
    original = Strike()
    original.upgrade()
    original.bottled = True
    player = deck(original)
    enter_event(monkeypatch, Duplicator(), [0], [0])
    assert len(player.deck) == 2
    duplicate = next(item for item in player.deck if item is not original)
    assert duplicate.idstr == original.idstr
    assert duplicate.upgrade_level == original.upgrade_level
    assert original.bottled and not duplicate.bottled
    assert not player.card_manager.get_pile("hand")


def test_ancient_writing_only_upgrades_real_starter_strikes_and_defends(monkeypatch):
    cards = [Strike(), DefectDefend(), PommelStrike()]
    deck(*cards)
    enter_event(monkeypatch, AncientWriting(), [1])
    assert [item.upgrade_level for item in cards] == [1, 1, 0]


def test_living_wall_disables_growth_when_deck_has_no_upgrade_target(monkeypatch):
    target = Strike()
    target.upgrade()
    deck(target)
    requests = enter_event(monkeypatch, LivingWall(), [0], [0])
    assert not requests[0].options[2].enabled


@pytest.mark.parametrize("eligible", [0, 1])
def test_augmenter_disables_transform_with_too_few_candidates(monkeypatch, eligible):
    deck(card("CurseOfTheBell"), *[Strike() for _ in range(eligible)])
    requests = enter_event(monkeypatch, Augmenter(), [0])
    assert not requests[0].options[1].enabled


@pytest.mark.parametrize("ascension", [0, 15])
def test_cleric_does_not_offer_paid_purification_without_targets(monkeypatch, ascension):
    bottled = Strike()
    bottled.bottled = True
    player = deck(bottled, card("CurseOfTheBell"))
    player.gold = 200
    game_state.ascension = ascension
    requests = enter_event(monkeypatch, TheClericEvent(), [2])
    assert not requests[0].options[1].enabled
    assert player.gold == 200


def test_bonfire_excludes_protected_and_bottled_cards(monkeypatch):
    bottled = Strike()
    bottled.bottled = True
    ordinary = Strike()
    player = deck(card("AscendersBane"), bottled, ordinary)
    requests = enter_event(monkeypatch, BonfireSpirits(), [0])
    assert len(requests[0].options) == 1
    assert ordinary not in player.deck and bottled in player.deck


def test_note_accepts_ordinary_curse_and_excludes_bottled_and_protected(monkeypatch, tmp_path):
    monkeypatch.setattr(a_note_for_yourself, "STORAGE_FILE", tmp_path / "note.json")
    bottled = Strike()
    bottled.bottled = True
    regret = card("Regret")
    protected = card("CurseOfTheBell")
    player = deck(bottled, protected, regret)
    requests = enter_event(monkeypatch, a_note_for_yourself.ANoteForYourself(), [0], [0])
    assert len(requests[1].options) == 2
    assert regret not in player.deck and bottled in player.deck and protected in player.deck
    assert a_note_for_yourself._load_stored_card() is None
    room = game_state.current_room
    assert room is not None
    room.leave()
    stored = a_note_for_yourself._load_stored_card()
    assert stored is not None and stored["name"] == "Regret"


def test_peace_pipe_uses_permanent_deck_protection_and_preserves_valid_purge(monkeypatch):
    bottled = Strike()
    bottled.bottled = True
    protected = card("AscendersBane")
    player = deck(bottled, protected)
    player.relics = [make_relic("PeacePipe")]
    room = RestRoom()
    game_state.current_room = room
    toke = room.local("toke")
    assert not any(str(option.name) == str(toke) for option in room._build_rest_menu().options)
    legal = Strike()
    player.deck.append(legal)
    menu = room._build_rest_menu()
    pick = next(i for i, option in enumerate(menu.options) if str(option.name) == str(toke))
    selections = iter(([pick], [0]))
    monkeypatch.setattr(game_state, "_resolve_debug_selection", lambda request: next(selections))
    game_state.add_action(menu)
    game_state.drive_actions()
    assert list(player.deck) == [bottled, protected]
