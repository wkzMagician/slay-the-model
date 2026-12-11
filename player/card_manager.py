"""Card pile management for the player."""
from engine.random_streams import get_rng

from typing import List, Optional, Union, Dict, Any
from cards.base import Card
from utils.types import PilePosType

class CardManager:
    """Manages card piles and card flow for the player.

    This class is intentionally generic; higher-level logic should live in actions.
    """

    HAND_LIMIT = 10

    def __init__(self, deck: Optional[List[Card]] = None) -> None:
        # Store all piles in a single dictionary for unified management
        self.piles: Dict[str, List[Card]] = {
            'deck': list(deck or []),
            'draw_pile': [],
            'discard_pile': [],
            'hand': [],
            'exhaust_pile': [],
            'limbo': [],
        }

    @property
    def deck(self) -> List[Card]:
        """Compatibility alias for older tests and call sites."""
        return self.piles['deck']

    def reset_for_combat(self) -> None:
        # Gather all cards from all piles (they belong to the player's deck)
        
        # Move all cards to draw_pile, clear other piles
        self.piles['draw_pile'] = []
        for card in self.piles['deck']:
            combat_copy = card.copy()
            setattr(combat_copy, "origin_card", getattr(card, "origin_card", card))
            self.piles['draw_pile'].append(combat_copy)
        self.piles['discard_pile'] = []
        self.piles['hand'] = []
        self.piles['exhaust_pile'] = []
        self.piles['limbo'] = []
        # CardGroup.initializeDeck consumes one shuffle-domain long even for
        # an empty/singleton deck, then uses Java48 Collections.shuffle.
        get_rng("shuffle").shuffle(self.piles['draw_pile'])

    def shuffle_discard_to_draw(self) -> bool:
        """Move discard into draw pile and shuffle.

        Returns:
            True if the discard pile had at least one card (refill from discard).
            False if discard was empty — caller should stop trying to draw.
        """
        had_discard = bool(self.piles['discard_pile'])
        self.piles['draw_pile'].extend(self.piles['discard_pile'])
        self.piles['discard_pile'] = []
        get_rng("shuffle").shuffle(self.piles['draw_pile'])
        from engine.game_state import game_state

        player = game_state.player
        if player and getattr(player, "card_manager", None) is self:
            from engine.messages import ShuffleMessage
            from engine.runtime_api import publish_message

            publish_message(ShuffleMessage(owner=player))
        return had_discard

    def draw_one(self, *, allow_empty_shuffle: bool = False) -> Optional[Card]:
        if len(self.piles['hand']) >= self.HAND_LIMIT:
            return None
        if not self.piles['draw_pile']:
            if not self.piles['discard_pile'] and not allow_empty_shuffle:
                return None
            if not self.shuffle_discard_to_draw():
                return None
        card = self.piles['draw_pile'].pop()
        self.add_to_pile(card, 'hand', PilePosType.TOP)
        return card

    def draw_many(self, amount: int) -> List[Card]:
        drawn = []
        for _ in range(amount):
            # An overdraw can schedule an empty shuffle after drawing real cards.
            card = self.draw_one(allow_empty_shuffle=bool(drawn))
            if not card:
                break
            drawn.append(card)
        return drawn
        
    def get_card_location(self, card: Card) -> Optional[str]:
        """Get the current location of a card."""
        for pile_name, pile in self.piles.items():
            if card in pile:
                return pile_name
        return None
    
    def add_to_pile(self, card: Card, pile: str, pos: PilePosType) -> bool:
        """Add a card to a specified pile."""
        if pile not in self.piles:
            return False

        if pile == 'hand' and len(self.piles['hand']) >= self.HAND_LIMIT:
            pile = 'discard_pile'
            pos = PilePosType.TOP

        if pos == PilePosType.TOP:
            self.piles[pile].append(card)
        elif pos == PilePosType.BOTTOM:
            self.piles[pile].insert(0, card)
        elif pos == PilePosType.RANDOM:
            index = get_rng("card_random").randint(0, len(self.piles[pile]) - 1) if self.piles[pile] else 0
            self.piles[pile].insert(index, card)
        return True
            
    def remove_from_pile(self, card: Card, pile: str) -> bool:
        """Remove a card from a specified pile.
        
        Returns:
            bool: True if the card was removed, False otherwise.
        """
        if pile in self.piles and card in self.piles[pile]:
            self.piles[pile].remove(card)
            return True
        return False

    def move_to(self, card: Card, dst: str, src: Optional[str] = None, pos: Optional[PilePosType] = None) -> bool:
        """Move a card to a specified pile.
        
        Args:
            card: The card to move (Card object)
            dst: Destination pile name ('deck', 'draw_pile', 'discard_pile', 'hand', 'exhaust_pile')
            src: Source pile name ('deck', 'draw_pile', 'discard_pile', 'hand', 'exhaust_pile')
            pos: Position to add the card in the destination pile (PilePosType)
            
        Returns:
            bool: True if the card was successfully moved, False otherwise.
        """
        if dst not in self.piles or (pos is not None and pos not in tuple(PilePosType)):
            return False

        source_pile = self.get_card_location(card) if src is None else src
        if source_pile is None:
            return False
        if dst == "hand" and source_pile != dst and len(self.piles[dst]) >= self.HAND_LIMIT:
            return False
        if not self.remove_from_pile(card, source_pile):
            return False
        return self.add_to_pile(card, dst, pos or PilePosType.TOP)

    def exhaust(self, card: Card, src: Optional[str]) -> bool:
        """Exhaust a card (move to exhaust pile).
        
        Args:
            card: The card to exhaust (Card object or card ID)
            src: Source pile name ('deck', 'draw_pile', 'discard_pile', 'hand')
            
        Returns:
            bool: True if the card was successfully exhausted, False otherwise.
        """
        source_pile = self.get_card_location(card) if src is None else src
        return source_pile not in (None, "exhaust_pile") and self.move_to(
            card, "exhaust_pile", source_pile, PilePosType.TOP,
        )
    
    def discard(self, card: Card, src: Optional[str]) -> bool:
        """Discard a card (move to discard pile).
        
        Args:
            card: The card to discard (Card object or card ID)
            src: Source pile name ('deck', 'draw_pile', 'hand')
            
        Returns:
            bool: True if the card was successfully discarded, False otherwise.
        """
        return self.move_to(card, 'discard_pile', src, PilePosType.TOP)

    def get_pile(self, pile: str) -> List[Card]:
        """Get a pile by location name."""
        target_pile = self.piles.get(pile)
        if target_pile is None:
            raise ValueError(f"Invalid pile name: {pile}")
        return target_pile
