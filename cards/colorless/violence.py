"""
Colorless Rare Skill card - Violence
"""
from engine.random_streams import StreamRandom, get_rng
from engine.runtime_api import add_action

from typing import List, cast
from actions.base import Action
from cards.base import Card
from entities.creature import Creature
from utils.dynamic_values import get_magic_value
from utils.registry import register
from utils.types import CardType, RarityType


@register("action")
class ViolenceSelectionAction(Action):
    """Move selected attacks from the current draw pile into hand."""

    def __init__(self, amount: int):
        self.amount = amount

    def execute(self) -> None:
        from engine.game_state import game_state

        player = game_state.player
        if player is None:
            return

        manager = player.card_manager
        candidates = []
        card_rng = cast(StreamRandom, get_rng("card_random"))
        for card in manager.get_pile("draw_pile"):
            if card.card_type != CardType.ATTACK:
                continue
            if candidates:
                candidates.insert(card_rng.random_int(len(candidates) - 1), card)
            else:
                candidates.append(card)

        shuffle_rng = get_rng("shuffle")
        for _ in range(min(self.amount, len(candidates))):
            shuffle_rng.shuffle(candidates)
            card = candidates.pop(0)
            destination = "discard_pile" if len(manager.get_pile("hand")) >= manager.HAND_LIMIT else "hand"
            manager.move_to(card, destination, src="draw_pile")


@register("card")
class Violence(Card):
    """Put random Attacks from draw pile into hand, Exhaust"""

    card_type = CardType.SKILL
    rarity = RarityType.RARE

    base_cost = 0
    base_magic = {"cards": 3}
    base_exhaust = True
    
    upgrade_magic = {"cards": 4}

    def on_play(self, targets: List[Creature] = []):
        super().on_play(targets)
        add_action(ViolenceSelectionAction(get_magic_value(self, "cards")))
