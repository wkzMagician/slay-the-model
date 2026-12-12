"""Slimed status card."""

from cards.base import Card
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class Slimed(Card):
    """Pay one energy to exhaust this status."""

    card_type = CardType.STATUS
    rarity = RarityType.COMMON
    base_cost = 1
    base_exhaust = True
