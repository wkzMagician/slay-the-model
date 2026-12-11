"""Cursed Tome offers a book reward in exchange for health."""
from engine.random_streams import get_rng
from engine.runtime_api import add_actions

from events.base_event import Event
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.reward import AddRelicAction
from actions.combat import LoseHPAction
from actions.base import LambdaAction
from localization import LocalStr
from relics.base import Relic
from utils.option import Option
from utils.registry import get_registered_instance
from engine.game_state import game_state


@register_event(category='event', event_id='cursed_tome', acts=[2], weight=100)
class CursedTome(Event):
    """
    Cursed Tome - HP for a dedicated book reward.
    
    Sequential state machine:
    - [Read] -> [Continue] Lose 1 HP -> repeat with 2 HP, 3 HP
    - After 3 reads: [Take] Lose 10 (15) HP -> Offer a book reward
    - After 3 reads: [Stop] Lose 3 HP
    - [Leave] Nothing happens (available at any time)
    """
    
    BOOK_RELICS = ("Necronomicon", "Enchiridion", "NilrysCodex")
    
    def __init__(self):
        super().__init__()
        self.read_count = 0
        self._taking_book = False
        self._pending_book: Relic | None = None
    
    def trigger(self) -> None:
        if self._taking_book or self.event_ended:
            return
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.cursed_tome.description'
        ))
        
        # HP cost for Take: 10 normal, 15 on A15+
        take_hp_cost = 15 if game_state.ascension >= 15 else 10
        
        # Build options based on state
        options = []
        
        if self.read_count < 3:
            # Reading phase: show Continue option
            read_hp = self.read_count + 1  # 1, 2, 3
            options.append(Option(
                name=LocalStr('events.cursed_tome.continue'),
                detail=LocalStr('events.cursed_tome.continue_detail', hp=read_hp),
                actions=[LambdaAction(self._read_page, args=(read_hp,))]
            ))
        else:
            # After 3 reads, show Take and Stop options
            options.append(Option(
                name=LocalStr('events.cursed_tome.take'),
                detail=LocalStr('events.cursed_tome.take_detail', hp=take_hp_cost),
                actions=[LambdaAction(self._take_book, args=(take_hp_cost,))],
            ))
            # Stop: Just lose 3 HP
            options.append(Option(
                name=LocalStr('events.cursed_tome.stop'),
                detail=LocalStr('events.cursed_tome.stop_detail', hp=3),
                actions=[
                    LoseHPAction(amount=3),
                    LambdaAction(lambda: self.end_event()),
                ]
            ))
        
        if self.read_count == 0:
            options.append(Option(
                name=LocalStr('events.cursed_tome.leave'),
                detail=LocalStr('events.no_effect'),
                actions=[LambdaAction(self.end_event)],
            ))
        
        actions.append(InputRequestAction(
            title=LocalStr('events.cursed_tome.title'),
            options=options
        ))
        
        add_actions(actions)

    def _read_page(self, cost: int) -> None:
        if self.event_ended or self.read_count >= 3 or cost != self.read_count + 1:
            return
        self.read_count += 1
        add_actions([LoseHPAction(amount=cost), LambdaAction(self._continue_reading)], to_front=True)

    def _continue_reading(self) -> None:
        if game_state.player.is_dead():
            self.end_event()
        else:
            self.trigger()

    def _take_book(self, cost: int) -> None:
        if self._taking_book or self.event_ended:
            return
        self._taking_book = True
        add_actions([LoseHPAction(amount=cost), LambdaAction(self._offer_book)], to_front=True)

    def _offer_book(self) -> None:
        player = game_state.player
        if player is None or player.is_dead() or self.event_ended or self._pending_book is not None:
            return
        owned = {getattr(relic, "idstr", None) for relic in player.relics}
        candidates = [key for key in self.BOOK_RELICS if key not in owned] or ["Circlet"]
        key = candidates[get_rng("misc").randint(0, len(candidates) - 1)]
        book = get_registered_instance("relic", key)
        if not isinstance(book, Relic):
            raise RuntimeError(f"Missing Cursed Tome reward: {key}")
        self._pending_book = book
        add_actions([InputRequestAction(
            title=LocalStr("events.cursed_tome.title"),
            options=[
                Option(
                    name=LocalStr("events.cursed_tome.claim_book", book=book.local("name")),
                    detail=book.local("description"),
                    actions=[LambdaAction(self._settle_book, args=(True,))],
                ),
                Option(
                    name=LocalStr("events.cursed_tome.leave"),
                    detail=LocalStr("events.cursed_tome.skip_book_detail"),
                    actions=[LambdaAction(self._settle_book, args=(False,))],
                ),
            ],
        )], to_front=True)

    def _settle_book(self, claim: bool) -> None:
        book = self._pending_book
        if self.event_ended or book is None:
            return
        self._pending_book = None
        actions = [AddRelicAction(book)] if claim else []
        add_actions([*actions, LambdaAction(self.end_event)], to_front=True)
