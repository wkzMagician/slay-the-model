from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from actions.base import Action
from typing import Callable, List, Optional, TYPE_CHECKING
from localization import LocalStr, t
from utils.option import Option
from utils.registry import register
from utils.types import CardType, PilePosType, RarityType
from utils.random import get_random_card, get_random_card_reward
if TYPE_CHECKING:
    from cards.base import Card
    from player.player import Player


def try_block_curse_with_omamori(player: "Player", card: "Card") -> bool:
    for relic in list(player.relics):
        if getattr(relic, "idstr", None) != "Omamori":
            continue
        negate_curse = getattr(relic, "try_negate_curse", None)
        if negate_curse is not None and negate_curse():
            print(f"[Relic] Omamori negated curse: {card.display_name.resolve()}")
            return True
    return False

def _print_hand_full_redirect(card) -> None:
    discard_name = t("combat.discard_pile", default="Discard Pile")
    print(f"[{t('ui.hand', default='Hand')}] {t('combat.hand_full', default='is full')}. {card.display_name.resolve()} {t('combat.to_pile', default='to')} {discard_name}")


def _print_hand_full_cannot_draw() -> None:
    print(t("combat.hand_full_no_draw", default="Hand is full. Cannot draw cards."))


@register("action")
class RemoveCardAction(Action):
    """Choose a card to remove from src pile
    
    Required:
        card (Card): Card to remove
        src_pile (str): Card location
        
    Optional:
        None
    """
    def __init__(self, card, src_pile: str):
        self.card = card
        self.src_pile = src_pile
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if self.card and game_state.player:
            if hasattr(game_state.player, "card_manager"):
                on_remove = getattr(self.card, "on_remove", None)
                if callable(on_remove):
                    on_remove()
                game_state.player.card_manager.remove_from_pile(self.card, self.src_pile)

@register("action")
class AddCardAction(Action):
    """Add a specific card to a pile

    Required:
        card (Card): Card to add
        dest_pile (str): Destination pile

    Optional:
        source (str): Source of card ("reward", "enemy", etc.)
        position (PilePosType): Position in pile (TOP or BOTTOM), default TOP
        omamori_checked (bool): The source already checked for a curse block.
        
    Warning:
        This action doesn't copy the card
    """
    def __init__(
        self,
        card,
        dest_pile: Optional[str] = None,
        source: Optional[str] = None,
        position: PilePosType = PilePosType.TOP,
        chance: float = 1.0,
        target=None,
        *,
        omamori_checked: bool = False,
    ):
        self.card = card
        self.dest_pile = dest_pile
        self.source = source
        self.position = position
        self.chance = chance
        self.omamori_checked = omamori_checked
        # Legacy call sites still pass target=player for AddCardAction.
        # The action always resolves against game_state.player, so keep the
        # argument for backward compatibility and ignore it.
        self.target = target

    def execute(self) -> None:
        from engine.game_state import game_state
        from engine.messages import CardDrawnMessage
        from engine.messages import CardAddedToPileMessage
        from utils.types import CardType

        # Check probability if chance < 1.0
        if self.chance < 1.0 and get_rng("card_random").random() >= self.chance:
            # Chance check failed - don't add the card
            return

        if self.card and game_state.player:
            if hasattr(game_state.player, "card_manager"):
                target_pile = self.dest_pile or "deck"
                # Omamori: negate curse cards that would be added to deck.
                if (
                    target_pile == "deck"
                    and getattr(self.card, "card_type", None) == CardType.CURSE
                    and not getattr(self, "omamori_checked", False)
                    and try_block_curse_with_omamori(game_state.player, self.card)
                ):
                    return

                # Egg relics: upgrade qualifying cards before adding to deck.
                if target_pile == "deck":
                    for relic in list(game_state.player.relics):
                        hook = getattr(relic, "should_upgrade_added_card", None)
                        if not hook:
                            continue
                        if hook(self.card, target_pile) and self.card.can_upgrade():
                            self.card.upgrade()

                game_state.player.card_manager.add_to_pile(self.card, target_pile, pos=self.position)
                get_card_location = getattr(game_state.player.card_manager, "get_card_location", None)
                actual_pile_obj = (
                    get_card_location(self.card)
                    if callable(get_card_location)
                    else target_pile
                )
                actual_pile = actual_pile_obj if isinstance(actual_pile_obj, str) else target_pile

                # Ceramic Fish: whenever a card is added to deck, gain 9 gold.
                publish_message(
                    CardAddedToPileMessage(
                        card=self.card,
                        owner=game_state.player,
                        dest_pile=actual_pile,
                        source=self.source,
                        position=self.position,
                    )
                )
                # Only show [Reward] for actual rewards, use appropriate prefix for others
                # Localize pile name
                pile_name = t(f'combat.{actual_pile}', default=actual_pile)
                if self.source is None:
                    print(f"{t('combat.card_added', default='Added')} {self.card.display_name.resolve()} {t('combat.to_pile', default='to')} {pile_name}")
                elif self.source == "reward":
                    print(f"[{t('combat.reward', default='Reward')}] {t('combat.card_added', default='Added')} {self.card.display_name.resolve()} {t('combat.to_pile', default='to')} {pile_name}")
                elif self.source == "enemy":
                    print(f"[{t('combat.enemy', default='Enemy')}] {t('combat.card_added', default='Added')} {self.card.display_name.resolve()} {t('combat.to_pile', default='to')} {pile_name}")
                else:
                    print(f"[{self.source.title()}] {t('combat.card_added', default='Added')} {self.card.display_name.resolve()} {t('combat.to_pile', default='to')} {pile_name}")

                if target_pile == "hand" and actual_pile == "discard_pile":
                    _print_hand_full_redirect(self.card)

@register("action")
class ExhaustCardAction(Action):
    """Exhaust a card into exhaust pile.

    Required:
        card (Card): Card to exhaust

    Optional:
        source_pile (str): Source pile name
    """
    def __init__(self, card: "Card", source_pile: Optional[str] = None):
        self.card = card
        self.source_pile = source_pile

    def execute(self) -> None:
        from engine.game_state import game_state
        from engine.messages import CardExhaustedMessage
        if self.card and game_state.player and hasattr(game_state.player, "card_manager"):
            # Actually exhaust card
            exhausted = game_state.player.card_manager.exhaust(self.card, src=self.source_pile)
            if exhausted:
                self.card.on_exhaust()
                publish_message(
                    CardExhaustedMessage(
                        card=self.card,
                        owner=game_state.player,
                        source_pile=self.source_pile,
                    )
                )

            return

@register("action")
class DiscardCardAction(Action):
    """Discard a card into discard pile.

    Required:
        card (Card): Card to discard

    Optional:
        source_pile (str): Source pile name
        trigger_effects (bool): Whether this counts as a real discard trigger
    """
    def __init__(self, card: "Card", source_pile: Optional[str] = None, trigger_effects: bool = True):
        self.card = card
        self.source_pile = source_pile
        self.trigger_effects = trigger_effects

    def execute(self) -> None:
        from engine.game_state import game_state
        from engine.messages import CardDiscardedMessage
        if self.card and game_state.player and hasattr(game_state.player, "card_manager"):
            # Find source pile if not specified
            if self.source_pile is None:
                self.source_pile = game_state.player.card_manager.get_card_location(self.card)
            
            # Actually discard card
            discarded = game_state.player.card_manager.discard(self.card, src=self.source_pile)

            if discarded and getattr(self.card, "_rebound_to_draw", False):
                setattr(self.card, "_rebound_to_draw", False)
                game_state.player.card_manager.move_to(
                    self.card,
                    "draw_pile",
                    src="discard_pile",
                    pos=PilePosType.TOP,
                )
                return
            
            if discarded and self.trigger_effects:
                if game_state.current_combat is not None:
                    game_state.current_combat.combat_state.discarded_cards_this_turn += 1
                # The original notifies the remaining hand's didDiscard hooks
                # separately from the discarded card's own discard trigger.
                for hand_card in list(game_state.player.card_manager.get_pile("hand")):
                    hook = getattr(hand_card, "did_discard", None)
                    if callable(hook):
                        hook()
                publish_message(
                    CardDiscardedMessage(
                        card=self.card,
                        owner=game_state.player,
                        source_pile=self.source_pile,
                    )
                )

@register("action")
class DrawCardsAction(Action):
    """Draw cards from draw pile

    Required:
        count (int): Number of cards to draw

    Optional:
        after_draw: Receive only the cards drawn by this request, after their draw messages.
    """
    def __init__(self, count: int, *, after_draw: Optional[Callable[[List["Card"]], None]] = None):
        self.count = count
        self.after_draw = after_draw

    def execute(self) -> None:
        from engine.game_state import game_state
        from engine.messages import CardDrawnMessage

        if game_state.player and hasattr(game_state.player, "card_manager"):
            if any(getattr(power, "prevents_draw", False) for power in getattr(game_state.player, "powers", [])):
                return
            # Handle callable count (dynamic card draw amounts)
            count = self.count() if callable(self.count) else self.count
            cm = game_state.player.card_manager
            limit = cm.HAND_LIMIT
            if count > 0 and len(cm.piles["hand"]) >= limit:
                _print_hand_full_cannot_draw()
                return
            cards: List[Card] = cm.draw_many(count)
            if count > 0 and len(cards) < count and len(cm.piles["hand"]) >= limit:
                _print_hand_full_cannot_draw()
            
            # Note: Draw message is now printed in CombatState._print_combat_state()
            # after "Player Turn" header for better display order
            
            # TODO: Refactor execute/on_xxx hooks so they never return values.
            # TODO: Queue every follow-up effect explicitly through add_action/add_actions.
            # TODO: After each queued action, reevaluate combat state and pause cleanly for input.
            for card in cards:
                publish_message(
                    CardDrawnMessage(
                        card=card,
                        owner=game_state.player,
                    )
                )
            after_draw = getattr(self, "after_draw", None)
            if cards and after_draw is not None:
                after_draw(cards)

@register("action")
class ReplaceCardAction(Action):
    """Discard the card and draw one
    
    Required:
        card (Card): the card to replcae
        
    Optional:
        None
    """
    def __init__(self, card: "Card"):
        self.card = card
        
    def execute(self) -> None:
        from engine.game_state import game_state

        add_actions([
            DiscardCardAction(self.card),
            DrawCardsAction(count=1)
        ], to_front=True)

@register("action")
class ExhaustRandomCardAction(Action):
    """Exhaust random cards from a pile

    Required:
        pile (str): Source pile name
        amount (int): Number of cards to exhaust

    Optional:
        None
    """
    def __init__(self, pile: str = 'hand', amount: int = 1):
        self.pile = pile
        self.amount = amount

    def execute(self) -> None:
        from engine.game_state import game_state

        if not game_state.player:
            return

        card_manager = game_state.player.card_manager
        cards_in_pile = list(card_manager.get_pile(self.pile))

        if not cards_in_pile or self.amount <= 0:
            return

        if self.amount >= len(cards_in_pile):
            cards_to_exhaust = list(reversed(cards_in_pile))
        else:
            cards_to_exhaust = get_rng("card_random").sample(cards_in_pile, self.amount)
        add_actions([
            ExhaustCardAction(card=card, source_pile=self.pile)
            for card in cards_to_exhaust
        ], to_front=True)

@register("action")
class ShuffleAction(Action):
    """Shuffle discard pile into draw pile."""

    def execute(self):
        """Execute shuffle: move discard pile into draw pile and shuffle."""
        from engine.game_state import game_state
        from engine.messages import ShuffleMessage

        if not game_state.player or not hasattr(game_state.player, "card_manager"):
            return

        card_manager = game_state.player.card_manager

        discard_cards = list(card_manager.get_pile("discard_pile"))

        for card in discard_cards:
            card_manager.move_to(card, "draw_pile")

        # Combine and shuffle
        draw_cards = card_manager.get_pile("draw_pile")
        get_rng("shuffle").shuffle(draw_cards)
        
        publish_message(ShuffleMessage(owner=game_state.player))
