"""Generate a single random combat card with a temporary cost override."""

from actions.card import AddCardAction
from cards.base import Card
from engine.runtime_api import add_action
from utils.random import get_random_card
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class InfernalBlade(Card):
    """Infernal Blade."""

    card_type = CardType.SKILL
    rarity = RarityType.UNCOMMON

    base_cost = 1
    base_exhaust = True
    upgrade_cost = 0

    def on_play(self, targets=None):
        from engine.game_state import game_state

        super().on_play(targets or [])
        card = get_random_card(
            namespaces=[game_state.player.namespace],
            card_types=[CardType.ATTACK],
            exclude_starter=True,
            pool_kind="combat",
        )
        if card is not None:
            if card.cost >= 0:
                card.cost_until_end_of_turn = 0
            add_action(AddCardAction(card=card, dest_pile="hand"))
