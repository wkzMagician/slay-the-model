"""Event: A Note For Yourself - Shrine Event (All Acts, disabled A15+)

Cross-run card storage event that allows receiving a card from previous run
and storing a card for future runs.
"""
from engine.runtime_api import add_actions

import json
from pathlib import Path
from typing import Optional

from engine.card_pools import purgeable_deck_cards
from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.base import LambdaAction
from actions.card import AddCardAction, RemoveCardAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from cards.base import Card
from cards.namespaces import namespace_from_module
from utils.atomic_file import atomic_write

# Path for storing cross-run data
STORAGE_FILE = Path(__file__).parent.parent / "save_data" / "note_storage.json"


def _load_stored_card() -> Optional[dict]:
    """Load stored card data from previous run."""
    try:
        if STORAGE_FILE.exists():
            with open(STORAGE_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('stored_card')
    except (json.JSONDecodeError, IOError):
        pass
    return None


def _save_stored_card(card_data: Optional[dict]) -> None:
    """Atomically publish the card left for a future run."""
    encoded = json.dumps({"stored_card": card_data}).encode("utf-8")
    atomic_write(STORAGE_FILE, lambda stream: stream.write(encoded))


def _card_to_dict(card: Card) -> dict:
    """Convert card to storable dictionary."""
    return {
        'namespace': card.namespace,
        'name': card.__class__.__name__,
        'upgrade_level': int(card.upgrade_level),
    }


def _find_card_class(namespace: str, name: str):
    """Find a card class by character namespace and class name."""
    import importlib
    import pkgutil

    try:
        package = importlib.import_module(f"cards.{namespace}")
    except ModuleNotFoundError:
        return None
    prefix = package.__name__ + "."
    for _, module_name, _ in pkgutil.walk_packages(package.__path__, prefix):
        module = importlib.import_module(module_name)
        card_cls = getattr(module, name, None)
        if isinstance(card_cls, type) and card_cls.__name__ == name:
            if namespace_from_module(card_cls.__module__) == namespace:
                return card_cls
    return None


def _dict_to_card(data: dict) -> Optional[Card]:
    """Recreate card from stored dictionary."""
    namespace = data.get('namespace') if data else None
    name = data.get('name') if data else None
    if not namespace or not name:
        return None

    card_cls = _find_card_class(namespace, name)
    if card_cls is None:
        return None
    card = card_cls()
    for _ in range(int(data.get('upgrade_level', 0) or 0)):
        card.upgrade()
    return card


def _received_card() -> Card:
    """The card on the note. An unupgraded Iron Wave is the default."""
    stored = _dict_to_card(_load_stored_card() or {})
    if stored is not None:
        return stored
    from cards.ironclad.iron_wave import IronWave
    return IronWave()


@register_event(category='special', event_id='a_note_for_yourself', acts='shared', weight=100)
class ANoteForYourself(Event):
    """A Note For Yourself - cross-run card storage."""
    
    def __init__(self):
        super().__init__()
        self._pending_card: dict | None = None

    @classmethod
    def can_appear(cls) -> bool:
        return not game_state.config.daily_run and game_state.ascension < 15

    def trigger(self) -> None:
        received = _received_card()
        add_actions([
            DisplayTextAction(text_key="events.a_note_for_yourself.description"),
            InputRequestAction(title=LocalStr("events.a_note_for_yourself.title"), options=[
                Option(
                    name=LocalStr("events.a_note_for_yourself.take_and_give"),
                    detail=LocalStr("events.a_note_for_yourself.choose_detail", received=received.display_name),
                    actions=[LambdaAction(self._receive_card, args=(received,))],
                ),
                Option(
                    name=LocalStr("events.a_note_for_yourself.ignore"),
                    detail=LocalStr("events.no_effect"),
                    actions=[LambdaAction(self.end_event)],
                ),
            ]),
        ])

    def _receive_card(self, card: Card) -> None:
        AddCardAction(card, dest_pile="deck").execute()
        add_actions([LambdaAction(self._choose_card_to_leave)])

    def _choose_card_to_leave(self) -> None:
        cards = purgeable_deck_cards(game_state.player, exclude_bottled=True)
        if not cards:
            self.end_event()
            return

        add_actions([InputRequestAction(
            title=LocalStr("events.a_note_for_yourself.take_and_give"),
            options=[
                Option(
                    name=card.display_name,
                    detail=LocalStr("events.a_note_for_yourself.leave_detail", given=card.display_name),
                    actions=[LambdaAction(self._stage_card, args=(card,))],
                )
                for card in cards
            ],
        )], to_front=True)

    def _stage_card(self, card: Card) -> None:
        if self.event_ended:
            return
        if not any(candidate is card for candidate in purgeable_deck_cards(
                game_state.player, exclude_bottled=True)):
            self._choose_card_to_leave()
            return
        self._pending_card = _card_to_dict(card)
        RemoveCardAction(card, src_pile="deck").execute()
        self.end_event()

    def on_room_leave(self) -> None:
        pending = getattr(self, "_pending_card", None)
        if pending is not None:
            _save_stored_card(pending)
            self._pending_card = None
