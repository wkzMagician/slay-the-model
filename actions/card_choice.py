from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from actions.base import Action
from typing import List, Optional, TYPE_CHECKING
from localization import LocalStr, t
from utils.option import Option
from utils.registry import register
from utils.types import CardType, PilePosType, RarityType
from utils.random import get_card_reward_options
from engine.random_streams import get_rng
from engine.card_generation import fixed_choice_ids, fixed_choices, foreign_choices, library_choices, neow_choices
from engine.card_rewards import card_reward_count
from engine.card_pools import purgeable_deck_cards
if TYPE_CHECKING:
    from cards.base import Card

from actions.card_lifecycle import AddCardAction, ExhaustCardAction, RemoveCardAction, ReplaceCardAction
from actions.combat import ModifyMaxHpAction
from actions.card_transform import TransformAndUpgradeCardAction, TransformCardAction, UpgradeCardAction

class ChooseRemoveCardAction(Action):
    """Choose a card to remove from pile
    
    Required:
        pile (str): Card location ('deck' or 'hand')
        amount (int): Amount of cards to remove
        
    Optional:
        exclude_card_types (List[CardType]): Card types to exclude
        exclude_rarities (List[RarityType]): Rarities to exclude
        exclude_bottled (bool): Exclude bottled cards (default False)
    """
    def __init__(self, pile: str = 'hand', amount: int = 1,
                 exclude_card_types: Optional[List] = None,
                 exclude_rarities: Optional[List] = None,
                 exclude_bottled: bool = False, *,
                 purgeable_only: bool = False, auto_select_all: bool = False,
                 on_confirm: Action | None = None, on_cancel: Action | None = None):
        self.pile = pile
        self.amount = amount
        self.exclude_card_types = exclude_card_types
        self.exclude_rarities = exclude_rarities
        self.exclude_bottled = exclude_bottled
        self.purgeable_only = purgeable_only
        self.auto_select_all = auto_select_all
        self.on_confirm = on_confirm
        self.on_cancel = on_cancel
        
    def execute(self) -> None:
        from engine.game_state import game_state
        player = game_state.player
        if player is None:
            return
        from actions.display import InputRequestAction

        options = []
        if self.pile == "deck" and getattr(self, "purgeable_only", False):
            cards_in_pile = purgeable_deck_cards(player, exclude_bottled=self.exclude_bottled)
        else:
            cards_in_pile = player.card_manager.get_pile(self.pile)

        for card in cards_in_pile:
            # Filter by card type
            if self.exclude_card_types and card.card_type in self.exclude_card_types:
                continue
            # Filter by rarity
            if self.exclude_rarities and card.rarity in self.exclude_rarities:
                continue
            # Filter bottled cards
            if self.exclude_bottled and hasattr(card, 'bottled') and card.bottled:
                continue
            
            option = card.info() # card.display_name
            options.append(
                Option(
                    name = option,
                    actions = [
                        RemoveCardAction(card=card, src_pile=self.pile),
                    ]
                )
            )
        if getattr(self, "auto_select_all", False) and len(options) <= self.amount:
            add_actions([action for option in options for action in option.actions], to_front=True)
            return
        if not _finish_card_choice_options(options, self):
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_cards_to_remove"),
            options = options,
            max_select = self.amount,
            must_select = True
        )
        add_action(select_action, to_front=True)


def _finish_card_choice_options(options: list[Option], choice: Action) -> bool:
    """Attach the room continuation to each outcome of an optional card picker."""
    cancel = getattr(choice, "on_cancel", None)
    if not options:
        if cancel is not None:
            add_action(cancel, to_front=True)
        return False
    confirm = getattr(choice, "on_confirm", None)
    if confirm is not None:
        for option in options:
            option.actions.append(confirm)
    if cancel is not None:
        options.append(Option(LocalStr("ui.cancel"), [cancel], commands=["cancel", "back"]))
    return True

@register("action")         
class ChooseTransformCardAction(Action):
    """Choose a card to transform
    
    Required:
        pile (str): Card location ('deck' or 'hand')
        amount (int): Amount of cards to transform
        
    Optional:
        None
    """
    def __init__(self, pile: str = 'hand', amount: int = 1, *,
                 purgeable_only: bool = False, exclude_bottled: bool = False):
        self.pile = pile
        self.amount = amount
        self.purgeable_only = purgeable_only
        self.exclude_bottled = exclude_bottled
    
    def execute(self) -> None:
        from engine.game_state import game_state
        from actions.combat import ModifyMaxHpAction
        if not game_state.player:
            return
        pile = self.pile
        amount = self.amount
        
        card_manager = game_state.player.card_manager
        from actions.display import InputRequestAction

        options = []
        if pile == "deck" and getattr(self, "purgeable_only", False):
            cards_in_pile = purgeable_deck_cards(
                game_state.player, exclude_bottled=getattr(self, "exclude_bottled", False)
            )
        else:
            cards_in_pile = card_manager.get_pile(pile)

        for card in cards_in_pile:
            option = card.info() # card.display_name
            options.append(
                Option(
                    name = option,
                    actions = [
                        TransformCardAction(card=card, pile=pile),
                    ]
                )
            )
        if not options or (getattr(self, "purgeable_only", False) and len(options) < amount):
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_cards_to_transform"),
            options = options,
            max_select = amount,
            must_select = True
        )
        add_action(select_action, to_front=True)

@register("action")     
class ChooseUpgradeCardAction(Action):
    """Choose a card to upgrade
    
    Required:
        pile (str): Card location ('deck' or 'hand')
        amount (int): Amount of cards to upgrade (-1 to upgrade all)
        exclude_cards (List[Card])
        
    Optional:
        None
    """
    def __init__(self, pile: str = 'hand', amount: int = 1,
                 exclude_cards: Optional[List['Card']] = None, *,
                 on_confirm: Action | None = None, on_cancel: Action | None = None):
        self.pile = pile
        self.amount = amount
        self.exclude_cards = exclude_cards or []
        self.on_confirm = on_confirm
        self.on_cancel = on_cancel
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return
        pile = self.pile
        amount = self.amount
        
        card_manager = game_state.player.card_manager
        from actions.display import InputRequestAction

        options = []
        cards_in_pile = card_manager.get_pile(pile)

        for card in cards_in_pile:
            if not card.can_upgrade():
                continue
            if card in self.exclude_cards:
                continue
            
            # Create an upgraded copy so the preview shows post-upgrade values.
            upgraded_card = card.copy()
            upgraded_card.upgrade()
            
            # Build a compact upgrade preview: name + cost change + description change.
            from localization import ConcatLocalStr
            from utils.dynamic_values import resolve_card_value
            
            # Resolve costs.
            before_cost = resolve_card_value(card, 'cost')
            after_cost = resolve_card_value(upgraded_card, 'cost')
            
            # Resolve descriptions.
            before_desc = card.description.resolve() if hasattr(card, 'description') else ""
            after_desc = upgraded_card.description.resolve() if hasattr(upgraded_card, 'description') else ""
            
            # Format the upgrade preview.
            cost_display = f"{before_cost}"
            if before_cost != after_cost:
                cost_display = f"{before_cost}->{after_cost}"
            
            # If the description does not change, show it only once.
            if before_desc == after_desc:
                option = ConcatLocalStr(
                    card.display_name,
                    f" ({cost_display}) {before_desc}"
                )
            else:
                option = ConcatLocalStr(
                    card.display_name,
                    f" ({cost_display}) {before_desc} -> {after_desc}"
                )
            
            options.append(
                Option(
                    name = option,
                    actions = [
                        UpgradeCardAction(card)
                    ]
                )
            )
        if amount == -1:
            add_actions(
                [action for option in options for action in option.actions],
                to_front=True
            )
            return
        if not _finish_card_choice_options(options, self):
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_cards_to_upgrade"),
            options = options,
            max_select = amount,
            must_select = True
        )
        add_action(select_action, to_front=True)

@register("action")     
class ChooseExhaustCardAction(Action):
    """Choose exactly or up to the given number of cards to exhaust."""

    def __init__(self, pile: str = 'hand', amount: int = 1, *, must_select: bool = True):
        self.pile = pile
        self.amount = amount
        self.must_select = must_select
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return
        pile = self.pile
        amount = self.amount
        
        card_manager = game_state.player.card_manager
        from actions.display import InputRequestAction

        options = []
        cards_in_pile = card_manager.get_pile(pile)

        for card in cards_in_pile:
            option = card.info() # card.display_name
            options.append(
                Option(
                    name = option,
                    actions = [
                        ExhaustCardAction(card)
                    ]
                )
            )
        if not options:
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_cards_to_exhaust"),
            options = options,
            max_select = amount,
            must_select = self.must_select
        )
        add_action(select_action, to_front=True)

class _FinishDiscoveryAction(Action):
    # Original DiscoveryAction takes 16 updates at a fixed 1/60 s step.
    # The first opens the menu, leaving 15 independent groups of three.
    HIDDEN_GROUPS = 15

    def __init__(self, namespace: str | None, card_type: CardType | None):
        self.namespace = namespace
        self.card_type = card_type
        self.remaining = self.HIDDEN_GROUPS

    def _sample_group(self) -> None:
        fixed_choice_ids(
            3, [self.namespace] if self.namespace else None, None,
            [self.card_type] if self.card_type else None, "combat", get_rng("card_random"),
        )
        self.remaining -= 1

    def before_adding_cards(self) -> None:
        if self.remaining == self.HIDDEN_GROUPS:
            self._sample_group()

    def execute(self) -> None:
        while self.remaining:
            self._sample_group()


class _AddDiscoveredCardAction(AddCardAction):
    def __init__(self, card: "Card", finish: _FinishDiscoveryAction):
        super().__init__(card, dest_pile="hand")
        self.finish = finish

    def execute(self):
        self.finish.before_adding_cards()
        super().execute()


@register("action")
class ChooseAddRandomCardAction(Action):
    """Choose once from random candidates and add independent copies to a pile.
    
    Required:
        pile (str): Card location ('deck' or 'hand')
        total (int): Total amount of cards to choose from
        namespace (str): Card namespace
        rarity (str): Card rarity
        card_type (CardType): Card type (Attack, Skill, Power)
        cost_until_end_of_turn (int): Cost override for the added card until end of turn
        
    Optional:
        copies (int): Number of copies of the selected card, default 1
        must_select (bool): Require a selection instead of allowing skip, default False
    """

    cost_until_end_of_turn: Optional[int]

    def __init__(self, pile: str = 'hand', total: int = 3, namespace: Optional[str] = None, rarity: Optional[RarityType] = None,
                 card_type: Optional[CardType] = None, cost_until_end_of_turn: Optional[int] = None,
                 copies: int = 1, must_select: bool = False, pool_kind: Optional[str] = None,
                 selection_kind: str = "fixed"):
        self.pile = pile
        self.total = total
        self.namespace = namespace
        self.rarity = rarity
        self.card_type = card_type
        self.cost_until_end_of_turn = cost_until_end_of_turn
        self.copies = copies
        self.must_select = must_select
        self.pool_kind = pool_kind
        self.selection_kind = selection_kind
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return

        from actions.display import InputRequestAction

        options = []
        if self.selection_kind == "foreign":
            candidates = foreign_choices(self.total)
        elif self.selection_kind == "neow":
            candidates = neow_choices(self.total, self.namespace, self.rarity == RarityType.RARE)
        elif self.selection_kind in ("fixed", "discovery"):
            candidates = fixed_choices(
                self.total, [self.namespace] if self.namespace else None,
                [self.rarity] if self.rarity else None,
                [self.card_type] if self.card_type else None,
                self.pool_kind or ("current" if self.pile == "deck" else "combat"),
                get_rng("card" if self.pile == "deck" else "card_random"),
            )
        else:
            raise ValueError(f"Unknown card choice protocol: {self.selection_kind}")
        finish = _FinishDiscoveryAction(self.namespace, self.card_type) if self.selection_kind == "discovery" else None
        for random_card in candidates:
            # Apply a temporary cost override to the generated card.
            if self.cost_until_end_of_turn is not None and random_card.cost >= 0:
                random_card.cost_until_end_of_turn = self.cost_until_end_of_turn
            option = random_card.info() # random_card.display_name
            options.append(
                Option(
                    name = option,
                    actions = [
                        _AddDiscoveredCardAction(random_card.copy(), finish) if finish is not None
                        else AddCardAction(card=random_card.copy(), dest_pile=self.pile)
                        for _ in range(self.copies)
                    ]
                )
            )
        if not options:
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_random_card_to_add"),
            options = options,
            max_select = 1,
            must_select = self.must_select,
        )
        if finish is not None:
            add_actions([select_action, finish], to_front=True)
        else:
            add_action(select_action, to_front=True)

@register("action")
class ChooseReplaceCardAction(Action):
    """
    Choose a card to be replaced.
    
    Required:
        pile (str): Card location ('deck' or 'hand')
        amount (int): Amount of cards to remove
        
    Optional:
        None
    """
    
    def __init__(self, pile: str = 'hand', amount: int = -1, must_select: bool = False):
        self.pile = pile
        self.amount = amount
        self.must_select = must_select
    
    def execute(self) -> None:
        options = []
        from engine.game_state import game_state
        from actions.display import InputRequestAction
        hand = game_state.player.card_manager.get_pile('hand')
        for card in hand:
            option_name = card.info() # card.display_name
            options.append(
                Option(
                    name = option_name,
                    actions = [
                        ReplaceCardAction(card),
                    ]
                )
            )
        if not options:
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_random_card_to_add"),
            options = options,
            max_select = self.amount,
            must_select = self.must_select
        )
        add_action(select_action, to_front=True)

@register("action")
class ChooseMoveCardAction(Action):
    """Choose a card to move from one pile to another

    Required:
        src (str): Source pile name
        dst (str): Destination pile name
        amount (int): Amount of cards to move
        filter_card_type (CardType)

    Optional:
        position (PilePosType): Position in destination pile (TOP or BOTTOM), default TOP
    """
    def __init__(self, src: str, dst: str, amount: int = 1, filter_card_type: Optional[CardType] = None, position: PilePosType = PilePosType.TOP):
        self.src = src
        self.dst = dst
        self.amount = amount
        self.filter_card_type = filter_card_type
        self.position = position

    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return

        src_pile = self.src
        dst_pile = self.dst
        amount = self.amount

        card_manager = game_state.player.card_manager
        from actions.display import InputRequestAction

        options = []
        cards_in_pile = card_manager.get_pile(src_pile)
        
        if self.filter_card_type is not None:
            final_pile = []
            for card in cards_in_pile:
                if card.card_type == self.filter_card_type:
                    final_pile.append(card)
            cards_in_pile = final_pile

        for card in cards_in_pile:
            option = card.info() # card.display_name
            options.append(
                Option(
                    name = option,
                    actions = [
                        MoveCardAction(card=card, src_pile=src_pile, dst_pile=dst_pile, position=self.position),
                    ]
                )
            )

        if not options:
            return
        if len(options) == 1 and amount == 1:
            add_actions(options[0].actions, to_front=True)
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_cards_to_move"),
            options = options,
            max_select = amount,
            must_select = True
        )
        add_action(select_action, to_front=True)


@register("action")
class ChooseDiscardCardAction(Action):
    """Choose cards from hand to discard using DiscardCardAction semantics."""

    def __init__(self, pile: str = 'hand', amount: int = 1, must_select: bool = True):
        self.pile = pile
        self.amount = amount
        self.must_select = must_select

    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return

        from actions.card_lifecycle import DiscardCardAction
        from actions.display import InputRequestAction

        options = []
        for card in game_state.player.card_manager.get_pile(self.pile):
            options.append(
                Option(
                    name=card.info(),
                    actions=[DiscardCardAction(card=card, source_pile=self.pile)],
                )
            )

        if not options:
            return
        if len(options) == 1 and self.amount == 1:
            add_actions(options[0].actions, to_front=True)
            return
        add_action(
            InputRequestAction(
                title=LocalStr("ui.choose_cards_to_move"),
                options=options,
                max_select=min(self.amount, len(options)) if self.amount != -1 else -1,
                must_select=self.must_select,
            ),
            to_front=True,
        )

@register("action")
class GamblingChipAction(Action):
    """Choose any opening cards, discard the whole selection, then refill."""

    def execute(self) -> None:
        from actions.base import LambdaAction
        from actions.card_lifecycle import DiscardCardAction, DrawCardsAction
        from actions.display import InputRequestAction
        from engine.game_state import game_state

        player = game_state.player
        if player is None:
            return
        hand = player.card_manager.get_pile("hand")
        if not hand:
            return
        selected: list[Card] = []

        def replace_selected():
            cards = [card for card in selected if card in player.card_manager.get_pile("hand")]
            if cards:
                add_actions([
                    *[DiscardCardAction(card, source_pile="hand") for card in cards],
                    DrawCardsAction(len(cards)),
                ], to_front=True)

        options = [
            Option(card.info(), [LambdaAction(lambda card=card: selected.append(card))])
            for card in list(hand)
        ]
        add_actions([
            InputRequestAction(
                title=LocalStr("ui.gambling_chip_choose"),
                options=options,
                max_select=-1,
                must_select=False,
            ),
            LambdaAction(replace_selected),
        ], to_front=True)


@register("action")
class ChooseCopyCardAction(Action):
    """Choose a card to copy and add to hand

    Required:
        pile (str): Source pile name ('hand' or 'deck')
        copies (int): Number of copies of the chosen card to make

    Optional:
        card_types (List[CardType]): List of allowed card types. If None, all types are allowed.
    """
    def __init__(self, pile: str = 'hand', copies: int = 1,
                 card_types: Optional[List['CardType']] = None, *, dest_pile: str = "hand"):
        self.pile = pile
        self.copies = copies
        self.card_types = card_types
        self.dest_pile = dest_pile

    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return

        pile = self.pile
        copies = self.copies
        card_types = self.card_types

        card_manager = game_state.player.card_manager
        from actions.display import InputRequestAction

        options = []
        cards_in_pile = card_manager.get_pile(pile)

        for card in cards_in_pile:
            # Filter by card types if specified
            if card_types is not None:
                if card.card_type not in card_types:
                    continue
                
            option = card.info() # card.display_name
            options.append(
                Option(
                    name = option,
                    actions = [
                        CopyCardAction(card=card, dest_pile=getattr(self, "dest_pile", "hand"))
                        for _ in range(copies)
                    ]
                )
            )

        if not options:
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_cards_to_copy"),
            options = options,
            max_select = 1,
            must_select = True
        )
        add_action(select_action, to_front=True)

@register("action")
class MoveCardAction(Action):
    """Move a specific card from one pile to another

    Required:
        card (Card): Card to move
        src_pile (str): Source pile name
        dst_pile (str): Destination pile name

    Optional:
        position (PilePosType): Position in destination pile (TOP or BOTTOM), default TOP
    """
    def __init__(self, card, src_pile: str, dst_pile: str, position: PilePosType = PilePosType.TOP,
                 *, cost_for_turn: int | None = None):
        self.card = card
        self.src_pile = src_pile
        self.dst_pile = dst_pile
        self.position = position
        self.cost_for_turn = cost_for_turn

    def execute(self) -> None:
        from engine.game_state import game_state
        if self.card is None or game_state.player is None:
            return
        moved = game_state.player.card_manager.move_to(
            self.card, self.dst_pile, src=self.src_pile, pos=self.position,
        )
        cost = getattr(self, "cost_for_turn", None)
        if moved and cost is not None and self.card._cost >= 0:
            self.card.cost_until_end_of_turn = cost

@register("action")
class CopyCardAction(Action):
    """Copy a card and add to hand

    Required:
        card (Card): Card to copy

    Optional:
        None
    """
    def __init__(self, card, *, dest_pile: str = "hand"):
        self.card = card
        self.dest_pile = dest_pile

    def execute(self) -> None:
        from engine.game_state import game_state
        if self.card and game_state.player:
            copy = self.card.copy()
            copy.bottled = False
            if hasattr(copy, "origin_card"):
                delattr(copy, "origin_card")
            if getattr(self, "dest_pile", "hand") == "deck":
                AddCardAction(copy, dest_pile="deck").execute()
            elif hasattr(game_state.player, "card_manager"):
                game_state.player.card_manager.add_to_pile(copy, "hand", pos=PilePosType.TOP)

@register("action")
class SetCostUntilEndOfTurnAction(Action):
    """Set cost override for this turn only.

    Required:
        card (Card): Card to modify
        cost_until_end_of_turn (int): Temporary cost value (None to reset)

    Optional:
        None
    """
    def __init__(self, card: "Card", cost_until_end_of_turn: Optional[int]):
        self.card = card
        self.cost_until_end_of_turn = cost_until_end_of_turn

    def execute(self) -> None:
        if self.card:
            self.card.cost_until_end_of_turn = self.cost_until_end_of_turn


@register("action")
class SetCostUntilPlayedAction(Action):
    """Set a persistent cost override that lasts until the card is played."""

    def __init__(self, card: "Card", cost: Optional[int]):
        self.card = card
        self.cost = cost

    def execute(self) -> None:
        if self.card:
            self.card.cost_until_played = self.cost

@register("action")
class MoveAndSetCostAction(Action):
    """Move a card and set its cost until played.
    
    Used by Forethought card: move card to bottom of draw pile, 
    and set its cost to 0 until played.

    Required:
        card (Card): Card to move
        src_pile (str): Source pile name
        dst_pile (str): Destination pile name
        cost_until_played (int): Cost override to keep until the card is played

    Optional:
        position (PilePosType): Position in destination pile (default BOTTOM)
    """
    def __init__(self, card: "Card", src_pile: str, dst_pile: str, 
                 cost_until_played: int = 0, position: PilePosType = PilePosType.BOTTOM):
        self.card = card
        self.src_pile = src_pile
        self.dst_pile = dst_pile
        self.cost_until_played = cost_until_played
        self.position = position

    def execute(self) -> None:
        from engine.game_state import game_state
        if self.card and game_state.player:
            if hasattr(game_state.player, "card_manager"):
                moved = game_state.player.card_manager.move_to(
                    self.card, self.dst_pile, src=self.src_pile, pos=self.position,
                )
                if moved and self.card._cost >= 0:
                    self.card.cost_until_played = self.cost_until_played

@register("action")
class ChooseMoveAndSetCostAction(Action):
    """Choose cards to move and set their temporary cost.
    
    Used by Forethought card: choose cards from hand, move to bottom 
    of draw pile, and set their cost to 0 until played.

    Required:
        src_pile (str): Source pile name
        dst_pile (str): Destination pile name
        amount (int): Number of cards to choose (-1 for any number)
        cost_until_played (int): Cost override to set until played (default 0)

    Optional:
        position (PilePosType): Position in destination pile (default BOTTOM)
        must_select (bool): Whether selection is required (default True)
    """
    def __init__(self, src_pile: str, dst_pile: str, amount: int = 1, 
                 cost_until_played: int = 0, position: PilePosType = PilePosType.BOTTOM,
                 must_select: bool = True):
        self.src_pile = src_pile
        self.dst_pile = dst_pile
        self.amount = amount
        self.cost_until_played = cost_until_played
        self.position = position
        self.must_select = must_select

    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return

        card_manager = game_state.player.card_manager
        from actions.display import InputRequestAction

        options = []
        cards_in_pile = card_manager.get_pile(self.src_pile)

        for card in cards_in_pile:
            option = card.info()
            options.append(
                Option(
                    name=option,
                    actions=[
                        MoveAndSetCostAction(
                            card=card, 
                            src_pile=self.src_pile, 
                            dst_pile=self.dst_pile,
                            cost_until_played=self.cost_until_played,
                            position=self.position
                        ),
                    ]
                )
            )

        if not options:
            return
        
        # amount = -1 means any number of cards
        max_select = self.amount if self.amount > 0 else len(cards_in_pile)
        
        select_action = InputRequestAction(
            title=LocalStr("ui.choose_cards_to_set_cost"),
            options=options,
            max_select=max_select,
            must_select=self.must_select
        )
        add_action(select_action, to_front=True)

@register("action")
class ChooseTransformAndUpgradeAction(Action):
    """Choose cards to transform and upgrade.
    
    Used by Astrolabe relic: Choose 3 cards, transform each into a random 
    card of the same color, then upgrade them.
    
    Required:
        pile (str): Card location ('deck' or 'hand')
        amount (int): Amount of cards to transform (default 3 for Astrolabe)
        
    Optional:
        None
    """
    def __init__(self, pile: str = 'deck', amount: int = 3):
        self.pile = pile
        self.amount = amount
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return
        pile = self.pile
        amount = self.amount
        
        card_manager = game_state.player.card_manager
        from actions.display import InputRequestAction

        options = []
        cards_in_pile = (
            purgeable_deck_cards(game_state.player) if pile == "deck" else card_manager.get_pile(pile)
        )

        for card in cards_in_pile:
            option = card.info() # card.display_name
            options.append(
                Option(
                    name = option,
                    actions = [
                        TransformAndUpgradeCardAction(card=card, pile=pile),
                    ]
                )
            )
        if not options:
            return
        if pile == "deck" and len(options) <= amount:
            add_actions([action for option in options for action in option.actions], to_front=True)
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_cards_to_transform_and_upgrade"),
            options = options,
            max_select = amount,
            must_select = True
        )
        add_action(select_action, to_front=True)

def card_reward_options(candidates: list["Card"], pile: str, *, allow_singing_bowl: bool) -> list[Option]:
    from engine.game_state import game_state

    options = [
        Option(name=card.info(), actions=[AddCardAction(card=card, dest_pile=pile)])
        for card in candidates
    ]
    if allow_singing_bowl and any(
        getattr(relic, "idstr", None) == "SingingBowl"
        and callable(getattr(relic, "can_choose_max_hp_instead_of_card", None))
        and getattr(relic, "can_choose_max_hp_instead_of_card")()
        for relic in game_state.player.relics
    ):
        options.append(Option(
            name=LocalStr("ui.gain_max_hp_instead", default="Gain +2 Max HP"),
            actions=[ModifyMaxHpAction(amount=2)],
        ))
    return options


@register("action")
class ChooseObtainCardAction(Action):
    """Choose a 1/N card to add to deck
    
    Required:
        total (int): Total amount of cards to choose from
        namespace (str): Card namespace
        encounter_type (str): Rarity protocol ("normal", "elite", "boss", "shop").
        use_rolling_offset (bool): Update rarity compensation while generating candidates.
        exclude_set (Optional[List[str]]): List of card idstrs to exclude (prevents duplicates)
        pile (str): Destination pile for selected card
        allow_upgraded (bool): Whether rewards can roll upgraded cards.
        
    Optional:
        None
    """
    def __init__(self, total: int = 3, namespace: Optional[str] = None, 
                 encounter_type: str = "normal", use_rolling_offset: bool = False,
                 exclude_set: Optional[List[str]] = None, pile: str = "deck",
                 allow_upgraded: bool = False, can_skip: bool = True,
                 selection_kind: str = "combat"):
        self.total = total
        self.namespace = namespace
        self.encounter_type = encounter_type
        self.use_rolling_offset = use_rolling_offset
        self.exclude_set = exclude_set or []
        self.pile = pile
        self.allow_upgraded = allow_upgraded
        self.can_skip = can_skip
        self.selection_kind = selection_kind
    
    def generate_candidates(self) -> list["Card"]:
        from engine.game_state import game_state
        if not game_state.player:
            return []

        if self.selection_kind == "library":
            candidates = library_choices(self.total)
        elif self.selection_kind == "combat":
            has_prismatic_shard = any(
                getattr(relic, "idstr", None) == "PrismaticShard"
                for relic in game_state.player.relics
            )
            reward_namespace = None if has_prismatic_shard else self.namespace
            candidates = get_card_reward_options(
                total=self.total,
                namespaces=[reward_namespace] if reward_namespace else None,
                encounter_type=self.encounter_type,
                use_rolling_offset=self.use_rolling_offset,
                exclude_set=self.exclude_set,
                allow_upgraded=self.allow_upgraded,
                preview_pile=self.pile,
            )
        else:
            raise ValueError(f"Unknown card reward protocol: {self.selection_kind}")
        return candidates

    def execute(self) -> None:
        ShowCardRewardAction(
            self.generate_candidates(), self.pile, self.can_skip,
            allow_singing_bowl=self.selection_kind != "library",
        ).execute()


@register("action")
class ShowCardRewardAction(Action):
    """Show candidates that were generated when the reward became available."""

    def __init__(self, candidates: list["Card"], pile: str, can_skip: bool, *, allow_singing_bowl: bool):
        self.candidates = candidates
        self.pile = pile
        self.can_skip = can_skip
        self.allow_singing_bowl = allow_singing_bowl

    def execute(self) -> None:
        from actions.display import InputRequestAction

        options = card_reward_options(self.candidates, self.pile, allow_singing_bowl=self.allow_singing_bowl)
        if not options:
            return
        select_action = InputRequestAction(
            title = LocalStr("ui.choose_random_card_to_add"),
            options = options,
            max_select = 1,
            must_select = not self.can_skip,
        )
        add_action(select_action, to_front=True)


class EventCombatCardRewardAction(Action):
    """Offer the standard card reward for a victory inside an event room."""

    def prepare(self) -> ShowCardRewardAction | None:
        from engine.game_state import game_state

        player = game_state.player
        if player is None:
            return None
        # Event rooms use ordinary rarity and get one reward regardless of elite triggers.
        candidates = ChooseObtainCardAction(
            total=card_reward_count(),
            namespace=player.namespace,
            use_rolling_offset=True,
            allow_upgraded=True,
        ).generate_candidates()
        if candidates:
            return ShowCardRewardAction(candidates, "deck", can_skip=True, allow_singing_bowl=True)
        return None

    def execute(self) -> None:
        reward = self.prepare()
        if reward is not None:
            reward.execute()


@register("action")
class MarkRetainCardAction(Action):
    def __init__(self, card):
        self.card = card

    def execute(self) -> None:
        if self.card is not None:
            setattr(self.card, 'retain_this_turn', True)


@register("action")
class ChooseRetainCardAction(Action):
    def __init__(self, pile: str = 'hand', amount: int = 1):
        self.pile = pile
        self.amount = amount

    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return
        from actions.display import InputRequestAction

        options = []
        for card in game_state.player.card_manager.get_pile(self.pile):
            options.append(Option(name=card.info(), actions=[MarkRetainCardAction(card=card)]))
        if not options:
            return
        if len(options) <= self.amount:
            add_actions([action for option in options for action in option.actions], to_front=True)
            return
        add_action(InputRequestAction(title=LocalStr("ui.choose_cards_to_move"), options=options, max_select=self.amount, must_select=False), to_front=True)


@register("action")
class SetNightmarePowerAction(Action):
    def __init__(self, card):
        self.card = card

    def execute(self) -> None:
        from engine.game_state import game_state
        from powers.definitions.nightmare import NightmarePower
        if game_state.player is not None and self.card is not None:
            game_state.player.add_power(NightmarePower(owner=game_state.player, stored_card=self.card))


@register("action")
class ChooseNightmareCardAction(Action):
    def __init__(self, pile: str = 'hand'):
        self.pile = pile

    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return
        from actions.display import InputRequestAction

        options = []
        for card in game_state.player.card_manager.get_pile(self.pile):
            options.append(Option(name=card.info(), actions=[SetNightmarePowerAction(card=card)]))
        if not options:
            return
        if len(options) == 1:
            add_actions(options[0].actions, to_front=True)
            return
        add_action(InputRequestAction(title=LocalStr("ui.choose_cards_to_copy"), options=options, max_select=1, must_select=True), to_front=True)


@register("action")
class ChooseCardLambdaAction(Action):
    """Choose card(s) from a pile and build follow-up actions from the selection."""

    def __init__(
        self,
        pile: str = "hand",
        amount: int = 1,
        title: Optional[LocalStr] = None,
        must_select: bool = True,
        action_builder=None,
        filter_fn=None,
    ):
        self.pile = pile
        self.amount = amount
        self.title = title or LocalStr("ui.choose_cards_to_move")
        self.must_select = must_select
        self.action_builder = action_builder
        self.filter_fn = filter_fn

    def execute(self) -> None:
        from engine.game_state import game_state
        from actions.display import InputRequestAction

        if not game_state.player or self.action_builder is None:
            return

        options = []
        for card in game_state.player.card_manager.get_pile(self.pile):
            if self.filter_fn is not None and not self.filter_fn(card):
                continue
            built_actions = self.action_builder(card)
            if built_actions is None:
                continue
            if not isinstance(built_actions, list):
                built_actions = [built_actions]
            options.append(Option(name=card.info(), actions=built_actions))

        if not options:
            return
        if len(options) == 1 and self.amount == 1:
            add_actions(options[0].actions, to_front=True)
            return
        add_action(
            InputRequestAction(
                title=self.title,
                options=options,
                max_select=self.amount,
                must_select=self.must_select,
            ),
            to_front=True,
        )
