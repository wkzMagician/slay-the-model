from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state
from typing import List, Optional, TYPE_CHECKING, cast

from tui.print_utils import tui_print
from actions.base import Action, LambdaAction
from localization import LocalStr, t
from utils.option import Option
from utils.registry import register, get_registered_instance
from utils.random import get_random_relic, get_random_potion, roll_standard_relic_tier
from utils.types import RarityType

# Use TYPE_CHECKING to avoid circular import
if TYPE_CHECKING:
    from potions.base import Potion
    from relics.base import Relic


def _handle_obtained_relic(relic: "Relic", *, replacing: "Relic | None" = None):
    from engine.game_state import game_state
    from engine.messages import RelicObtainedMessage

    if not relic or not game_state.player:
        return

    player = game_state.player
    if relic.idstr == "PotionBelt" and any(getattr(item, "idstr", None) == "PotionBelt" for item in player.relics):
        return
    if relic.idstr == "Circlet":
        from relics.global_relics.special import Circlet
        existing = next((item for item in player.relics if getattr(item, "idstr", None) == "Circlet"), None)
        if existing is not None:
            cast(Circlet, existing).counter += 1
            return
    replacement = relic.replaces_relic
    if replacing is not None:
        if replacing not in player.relics:
            return
        index = player.relics.index(replacing)
        replacing.on_lose()
        player.relics[index] = relic
        game_state.obtained_relics.add(replacing.idstr)
    elif replacement is not None:
        index = next((i for i, old in enumerate(player.relics) if getattr(old, "idstr", None) == replacement), None)
        if index is None:
            return
        player.relics[index] = relic
        game_state.obtained_relics.add(replacement)
    else:
        player.relics.append(relic)
    game_state.obtained_relics.add(relic.idstr)
    tui_print(t("ui.received_relic", default=f"Received relic: {relic.idstr}!", name=relic.local("name")))
    publish_message(
        RelicObtainedMessage(owner=game_state.player, relic=relic),
    )

# Reward actions
@register("action")
class AddRelicAction(Action):
    """Add a specific relic instance to player
    
    Required:
        relic (Relic): Relic instance to add
    """
    def __init__(self, relic: "Relic", *, replacing: "Relic | None" = None):
        self.relic = relic
        self.replacing = replacing
    
    def execute(self) -> None:
        """Execute: add relic to player"""
        from engine.game_state import game_state
        from relics.global_relics.special import BlueKey, GreenKey, RedKey

        if isinstance(self.relic, (RedKey, BlueKey, GreenKey)) and game_state.has_key(type(self.relic)):
            return
        if self.relic and game_state.player:
            _handle_obtained_relic(self.relic, replacing=getattr(self, "replacing", None))
            
@register("action")
class AddRelicByNameAction(Action):
    """Add a relic by its idstr/name to player
    
    Required:
        relic_id (str): Relic idstr/name to lookup and add
    """
    def __init__(self, relic_id: str):
        self.relic_id = relic_id
    
    def execute(self) -> None:
        """Execute: lookup relic by name and add to player"""
        from engine.game_state import game_state
        if self.relic_id and game_state.player:
            key = "PotionBelt" if self.relic_id == "PotionBeltShop" else self.relic_id
            relic = get_registered_instance("relic", key)
            if relic:
                _handle_obtained_relic(relic)
@register("action")
class AddRandomRelicAction(Action):
    """Add a random relic to player
    
    Required:
        rarities (List[RarityType]): Relic rarity (optional, defaults to all rarities)
        
    Optional:
        rarity (RarityType): Single rarity (will be converted to list)
        pool (str): Pool name for special relic pools (e.g., 'face')
    """
    def __init__(
        self,
        rarities: Optional[List[RarityType]] = None,
        rarity: Optional[RarityType] = None,
        pool: Optional[str] = None,
        characters: Optional[List[str]] = None,
        character: Optional[str] = None,
        exclude_relics: Optional[List[str]] = None,
    ):
        if rarities is not None:
            self.rarities: List[RarityType] = rarities if isinstance(rarities, list) else [rarities]
        elif rarity is not None:
            self.rarities = [rarity]
        else:
            # Default to all rarities
            from relics.base import RarityType as RT
            self.rarities = [RT.COMMON, RT.UNCOMMON, RT.RARE]
        self.pool = pool
        if characters is not None:
            self.characters = (
                characters if isinstance(characters, list) else [characters]
            )
        elif character is not None:
            self.characters = [character]
        else:
            self.characters = None
        self.exclude_relics: List[str] = list(exclude_relics or [])
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if game_state.player:
            relic = get_random_relic(
                characters=list(self.characters) if self.characters is not None else None,
                rarities=list(self.rarities),
                exclude=self.exclude_relics,
            )
            if relic:
                _handle_obtained_relic(relic)
            
@register("action")
class AddScreenlessRelicAction(Action):
    """Award a relic using the event rule for rewards without a selection screen."""

    def execute(self) -> None:
        from engine.game_state import game_state

        if game_state.player is None:
            return
        _handle_obtained_relic(game_state.relic_pools.draw_screenless(roll_standard_relic_tier()))


@register("action")
class AddEliteRelicAction(Action):
    """Grant an elite relic with the normal 50/33/17 tier distribution."""

    def __init__(self, non_campfire: bool = False):
        self.non_campfire = non_campfire

    def draw(self) -> "Relic | None":
        from engine.game_state import game_state
        from relics.global_relics.special import Circlet

        player = game_state.player
        if player is None:
            return None
        roll = get_rng("relic").randint(0, 99)
        tiers = [RarityType.COMMON, RarityType.UNCOMMON, RarityType.RARE]
        first = 0 if roll < 50 else (2 if roll > 82 else 1)
        excluded = list(game_state.obtained_relics | {
            str(getattr(relic, "idstr", "")) for relic in player.relics
        })
        relic = get_random_relic(rarities=[tiers[first]], exclude=excluded)
        if self.non_campfire:
            from relics.spawn_rules import CAMPFIRE_RELICS
            while relic is not None and relic.idstr in CAMPFIRE_RELICS:
                relic = get_random_relic(rarities=[tiers[first]], exclude=excluded)
        return relic if relic is not None else Circlet()

    def execute(self) -> None:
        relic = self.draw()
        if relic is not None:
            _handle_obtained_relic(relic)


@register("action")
class LoseRelicAction(Action):
    """Lose a specific relic from player
    
    Required:
        relic (Relic): Relic instance to lose
        
    Optional:
        None
    """
    def __init__(
        self,
        relic: Optional["Relic"] = None,
        relic_type: Optional[type] = None,
    ):
        self.relic = relic
        self.relic_type = relic_type
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return

        relics = game_state.player.relics
        lost = self.relic
        if lost not in relics:
            lost = next((relic for relic in relics
                         if self.relic_type is not None and isinstance(relic, self.relic_type)), None)
        if lost is not None:
            relics.remove(lost)
            on_lose = getattr(lost, "on_lose", None)
            if callable(on_lose):
                on_lose()

@register("action")
class ChooseBossRelicAction(Action):
    """Offer cached Boss candidates and resolve at most one choice."""
    def __init__(self, amount: int = 3, room=None):
        self.amount = amount
        self.room = room
        self._request = None
        self._presented = False
        self._resolved = False

    def execute(self) -> None:
        from actions.display import InputRequestAction
        from relics.boss_pool import draw_boss_relic_choices

        if self._presented or self._resolved or (self.room is not None and self.room.boss_choice_resolved):
            return
        if self._request is None:
            candidates = self.room.boss_relic_choices() if self.room is not None else draw_boss_relic_choices(self.amount)
            options = [
                Option(
                    name=LocalStr("ui.choose_relic", name=relic.local("name")),
                    detail=relic.display_description(),
                    actions=[LambdaAction(lambda relic=relic: self._resolve(relic))],
                )
                for relic in candidates
            ]
            options.append(Option(
                name=LocalStr("ui.skip_relic"),
                actions=[LambdaAction(lambda: self._resolve(None))],
            ))
            self._request = InputRequestAction(title=LocalStr("ui.choose_boss_relic"), options=options)
        self._presented = True
        add_action(self._request)

    def _resolve(self, relic) -> None:
        from actions.misc import LeaveRoomAction

        if self._resolved or (self.room is not None and self.room.boss_choice_resolved):
            return
        self._resolved = True
        if self.room is not None:
            self.room.boss_choice_resolved = True
        if relic is not None:
            _handle_obtained_relic(relic)
        if self.room is not None:
            add_action(LeaveRoomAction(room=self.room))

@register("action")            
class AddGoldAction(Action):
    """Add gold to player
    
    Required:
        amount (int): Amount of gold to add
        
    Optional:
        chance (float): Probability of adding gold (0.0-1.0). Default is 1.0 (always)
        source (str): direct, combat, event_combat, treasure, or stolen.
            Eligible reward bonuses are fixed at construction time.
    """
    def __init__(self, amount: int, chance: float = 1.0, source: str = "direct"):
        from engine.game_state import game_state

        self.amount = amount
        self.chance = chance
        self.source = source
        # RewardItem applies its bonus when the reward is created.
        if source in ("combat", "event_combat") and game_state.player:
            for relic in game_state.player.relics:
                hook = getattr(relic, "modify_gold_gained", None)
                if hook is not None:
                    self.amount = hook(self.amount)
    
    def execute(self) -> None:
        from engine.game_state import game_state
        from engine.messages import GoldGainedMessage
        if game_state.player:
            if self.chance == 1.0 or get_rng("misc").random() < self.chance:
                # Ectoplasm: block all gold gain.
                if any(getattr(relic, "idstr", None) == "Ectoplasm"
                       for relic in game_state.player.relics):
                    return

                if self.amount <= 0:
                    return
                modified_amount = self.amount
                
                game_state.player.gold += modified_amount
                tui_print(t("rewards.gold", default="Gained {amount} gold", amount=modified_amount))
                publish_message(
                    GoldGainedMessage(
                        owner=game_state.player,
                        amount=modified_amount,
                    ),
                )
            else:
                tui_print(t("rewards.gold_fail", default="Failed to gain gold", chance=self.chance))
            
@register("action")
class LoseGoldAction(Action):
    """Lose gold from player
    
    Required:
        amount (int): Amount of gold to lose
        
    Optional:
        None
    """
    def __init__(self, amount: int):
        self.amount = amount
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if game_state.player:
            if self.amount == 'all':
                loss = game_state.player.gold
            elif isinstance(self.amount, str):
                try:
                    loss = int(self.amount)
                except ValueError:
                    return
            else:
                loss = self.amount

            game_state.player.gold = max(0, game_state.player.gold - loss)
            
@register("action")
class AddRandomPotionAction(Action):
    """Generate a potion with the producer's sampling rules, then offer it."""

    def __init__(self, character: str, uniform: bool = False, *,
                 limited: bool = False, rng_domain: str = "potion"):
        self.character = character
        self.uniform = uniform
        self.limited = limited
        self.rng_domain = rng_domain
    
    def draw(self) -> "Potion | None":
        return get_random_potion(
            characters=[self.character],
            uniform=self.uniform,
            limited=self.limited,
            rng=get_rng(self.rng_domain),
        )
    def execute(self) -> None:
        potion = self.draw()
        if potion:
            AddPotionAction(potion=potion).execute()


def roll_combat_potion_reward(reward_count: int) -> "Potion | None":
    """Settle the potion drop before card rewards are generated."""
    from actions.misc import _has_relic
    from engine.game_state import game_state

    chance = 100 if _has_relic("White Beast Statue", game_state) else game_state.potion_drop_chance
    if reward_count >= 4:
        chance = 0
    if get_rng("potion").randint(0, 99) < chance:
        game_state.potion_drop_chance -= 10
        return AddRandomPotionAction(character=game_state.player.character).draw()
    game_state.potion_drop_chance += 10
    return None


@register("action")
class OfferRandomPotionRewardsAction(Action):
    """Draw all potion rewards before asking the player to claim any."""

    def __init__(self, count: int, *, character: str | None = None):
        self.count = count
        self.character = character

    def execute(self) -> None:
        rng = get_rng("potion")
        character = getattr(self, "character", None)
        characters = [character] if character is not None else None
        rewards = []
        for _ in range(self.count):
            potion = get_random_potion(characters=characters, uniform=True, rng=rng)
            if potion is not None:
                rewards.append(potion)
        if rewards:
            add_action(ChoosePotionRewardsAction(rewards), to_front=True)


@register("action")
class ChoosePotionRewardsAction(Action):
    """Offer the remaining fixed rewards, preserving them when a slot is freed."""

    def __init__(self, rewards: list["Potion"]):
        self.rewards = rewards

    def execute(self) -> None:
        from actions.display import InputRequestAction
        from engine.game_state import game_state

        player = game_state.player
        full = len(player.potions) >= player.potion_limit
        has_sozu = any(getattr(relic, "idstr", None) == "Sozu" for relic in player.relics)
        can_claim = not full or has_sozu
        options = []
        for index, potion in enumerate(self.rewards):
            remaining = self.rewards[:index] + self.rewards[index + 1:]
            actions: list[Action] = [AddPotionAction(potion=potion, allow_replace=False)]
            if remaining:
                actions.append(ChoosePotionRewardsAction(remaining))
            options.append(Option(
                name=potion.local("name"),
                actions=actions,
                enabled=can_claim,
                disabled_reason=LocalStr("ui.potion_reward_no_slot") if not can_claim else None,
            ))
        options.append(Option(name=LocalStr("ui.leave_potion_rewards"), actions=[]))
        if not can_claim:
            for index, potion in enumerate(player.potions):
                options.append(Option(
                    name=LocalStr("ui.discard_potion_reward_slot", name=potion.local("name")),
                    actions=[LosePotionAction(index=index), self],
                ))
        add_action(
            InputRequestAction(title=LocalStr("ui.potion_rewards_title"), options=options),
            to_front=True,
        )


@register("action")
class AddPotionAction(Action):
    """Add a potion to player
    
    Required:
        potion: potion instance
        
    Optional:
        None
    """
    def __init__(self, potion, *, allow_replace: bool = True, on_obtain: Action | None = None):
        self.potion = potion
        self.allow_replace = allow_replace
        self.on_obtain = on_obtain
    
    def execute(self) -> None:
        from engine.game_state import game_state
        from actions.display import InputRequestAction
        player = game_state.player
        if not player:
            return
        if self.potion is None:
            return
        # Sozu: player can no longer obtain potions.
        if any(getattr(relic, "idstr", None) == "Sozu" for relic in player.relics):
            return

        on_obtain = getattr(self, "on_obtain", None)
        if len(player.potions) >= player.potion_limit:
            if not self.allow_replace:
                return
            options = [
                Option(name=LocalStr("ui.skip_potion_option"), actions=[]),
            ]
            for index, existing in enumerate(player.potions):
                options.append(
                    Option(
                        name=LocalStr(
                            "ui.replace_potion_option",
                            name=existing.local("name"),
                        ),
                        actions=[
                            ReplacePotionAction(
                                index=index,
                                new_potion=self.potion,
                                on_obtain=on_obtain,
                            )
                        ],
                    )
                )
            add_action(
                InputRequestAction(
                    title="ui.potion_full_title",
                    options=options,
                ),
                to_front=True,
            )
            return

        added = player.potions.append(self.potion)
        if added:
            tui_print(t("ui.received_potion", default=f"Received potion: {self.potion.idstr}!", name=self.potion.local("name")))
            if on_obtain is not None:
                on_obtain.execute()

@register("action")
class ReplacePotionAction(Action):
    """Replace a potion at a specific index with a new potion.

    Required:
        index (int): Index of potion to replace
        new_potion (object): Potion instance to place

    Optional:
        None
    """
    def __init__(self, index: int, new_potion, *, on_obtain: Action | None = None):
        self.index = index
        self.new_potion = new_potion
        self.on_obtain = on_obtain

    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return
        if self.new_potion is None or not isinstance(self.index, int):
            return
        potions = game_state.player.potions
        if 0 <= self.index < len(potions):
            potions[self.index] = self.new_potion
            tui_print(t("ui.received_potion", default=f"Received potion: {self.new_potion.idstr}!", name=self.new_potion.local("name")))
            on_obtain = getattr(self, "on_obtain", None)
            if on_obtain is not None:
                on_obtain.execute()


@register("action")
class LosePotionAction(Action):
    """Lose a potion from player
    
    Required:
        index (int): Index of potion to lose
        OR
        potion: Potion instance to lose
        
    Optional:
        None
    """
    def __init__(self, index: Optional[int] = None, potion = None):
        self.index = index
        self.potion = potion
    
    def execute(self) -> None:
        from engine.game_state import game_state
        if not game_state.player:
            return
        
        if self.index is not None:
            # Remove by index
            if 0 <= self.index < len(game_state.player.potions):
                game_state.player.potions.pop(self.index)
        elif self.potion is not None:
            # Remove by instance
            if self.potion in game_state.player.potions:
                game_state.player.potions.remove(self.potion)
        
