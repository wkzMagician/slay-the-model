"""
Colorless Rare Skill card - Transmutation
"""
from engine.runtime_api import add_action, add_actions

from typing import List
from actions.base import LambdaAction
from actions.card import AddCardAction
from cards.base import Card
from entities.creature import Creature
from utils.random import get_random_card
from utils.registry import register
from utils.types import CardType, RarityType


@register("card")
class Transmutation(Card):
    """Add X random colorless cards, cost X energy, Exhaust"""

    card_type = CardType.SKILL
    rarity = RarityType.RARE

    base_cost = -1  # COST_X
    base_exhaust = True

    def on_play(self, targets: List[Creature] = []):
        super().on_play(targets)
        energy = getattr(self, "_x_cost_energy", 0)
        add_action(LambdaAction(self._generate_cards, args=[energy, self.upgrade_level > 0]))

    def _generate_cards(self, energy: int, upgraded: bool) -> None:
        from engine.game_state import game_state

        if any(getattr(relic, "idstr", None) == "ChemicalX" for relic in game_state.player.relics):
            energy += 2
        actions = []
        for _ in range(energy):
            card = get_random_card(namespaces=["colorless"], pool_kind="combat")
            if card is None:
                continue
            if upgraded:
                card.upgrade()
            if card._cost >= 0:
                card.cost_until_end_of_turn = 0
            actions.append(AddCardAction(card, dest_pile="hand"))
        add_actions(actions)
