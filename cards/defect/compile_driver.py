"""Defect common attack card - Compile Driver."""

from cards.base import Card
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class CompileDriver(Card):
    card_type = CardType.ATTACK
    rarity = RarityType.COMMON

    base_cost = 1
    base_damage = 7
    upgrade_damage = 10

    @property
    def draw(self) -> int:
        from engine.game_state import game_state

        player = getattr(game_state, "player", None)
        if player is None:
            return 0
        orb_types = {type(orb).__name__ for orb in player.orb_manager.orbs}
        return len(orb_types)
