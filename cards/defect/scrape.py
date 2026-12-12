"""Defect uncommon attack card - Scrape."""

from typing import List

from actions.card_lifecycle import DiscardCardAction, DrawCardsAction
from cards.base import Card
from engine.runtime_api import add_action, add_actions
from entities.creature import Creature
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class Scrape(Card):
    card_type = CardType.ATTACK
    rarity = RarityType.UNCOMMON

    base_cost = 1
    base_damage = 7
    base_magic = {"draw": 4}
    upgrade_damage = 10
    upgrade_magic = {"draw": 5}

    def on_play(self, targets: List[Creature] = []):
        super().on_play(targets)
        add_action(DrawCardsAction(count=self.get_magic_value("draw"), after_draw=self._discard_nonzero))

    @staticmethod
    def _discard_nonzero(cards: List[Card]) -> None:
        add_actions([
            DiscardCardAction(card, source_pile="hand")
            for card in cards if card._cost < 0 or card.cost != 0
        ])
