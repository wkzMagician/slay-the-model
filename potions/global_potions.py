from engine.random_streams import get_rng
# Global Potions - Available to all characters
from typing import List
from actions.base import Action, LambdaAction
from actions.card import ChooseAddRandomCardAction, DiscardCardAction, DrawCardsAction
from actions.card_choice import GamblingChipAction
from actions.combat import DealDamageAction, GainBlockAction, GainEnergyAction, ApplyPowerAction, HealAction
from actions.display import InputRequestAction
from actions.misc import EscapeAction
from actions.reward import AddPotionAction, AddRandomPotionAction
from potions.base import Potion
from utils.types import CardType, DamageType, EnemyType, RarityType, TargetType
from utils.option import Option
from utils.random import get_random_card
from utils.registry import register
from localization import LocalStr

# Common Potions
@register("potion")
class AttackPotion(Potion):
    """From 3 random Attack cards, choose 1 to add to hand (cost 0)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Attack Potion"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2

    def on_use(self, targets) -> None:
        self.queue_actions([ChooseAddRandomCardAction(
            selection_kind="discovery",
            pile='hand',
            total=3,
            card_type=CardType.ATTACK,
            cost_until_end_of_turn=0,
            copies=self.amount,
            must_select=False,
        )])

@register("potion")
class BlockPotion(Potion):
    """Gain 12 Block (24 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Block Potion"

    def __init__(self):
        super().__init__()
        self._amount = 12  # Sacred Bark doubles to 24

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([GainBlockAction(block=self.amount, target=game_state.player)])

@register("potion")
class ColorlessPotion(Potion):
    """From 3 random Colorless cards, choose 1 to add to hand (cost 0)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Colorless Potion"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2

    def on_use(self, targets) -> None:
        self.queue_actions([ChooseAddRandomCardAction(
            selection_kind="discovery",
            pile='hand',
            total=3,
            namespace="colorless",
            cost_until_end_of_turn=0,
            copies=self.amount,
            must_select=True,
        )])

@register("potion")
class DexterityPotion(Potion):
    """Gain 2 Dexterity (4 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Dexterity Potion"

    def __init__(self):
        super().__init__()
        self._amount = 2  # Sacred Bark doubles to 4

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="Dexterity", target=game_state.player, amount=self.amount)])

@register("potion")
class EnergyPotion(Potion):
    """Gain 2 Energy (4 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Energy Potion"

    def __init__(self):
        super().__init__()
        self._amount = 2  # Sacred Bark doubles to 4

    def on_use(self, targets) -> None:
        self.queue_actions([GainEnergyAction(energy=self.amount)])

@register("potion")
class ExplosivePotion(Potion):
    """Deal 10 damage to all enemies (20 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Explosive Potion"
    target_type = TargetType.ENEMY_ALL
    def __init__(self):
        super().__init__()
        self._amount = 10  # Sacred Bark doubles to 20

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        actions = []
        # targets is already resolved as list of all enemies
        for enemy in targets:
            actions.append(
                DealDamageAction(
                    damage=self.amount,
                    target=enemy,
                    source=game_state.player,
                    damage_type=DamageType.MAGICAL,
                )
            )
        self.queue_actions(actions)

@register("potion")
class FearPotion(Potion):
    """Apply 3 Vulnerable to target enemy (6 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Fear Potion"
    target_type = TargetType.ENEMY_SELECT
    def __init__(self):
        super().__init__()
        self._amount = 3  # Sacred Bark doubles to 6

    def on_use(self, targets) -> None:
        # Apply Vulnerable to single target enemy
        self.queue_actions([ApplyPowerAction(power="Vulnerable", target=targets[0], amount=self.amount, duration=self.amount)])

@register("potion")
class FirePotion(Potion):
    """Deal 20 damage to target enemy (40 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Fire Potion"
    target_type = TargetType.ENEMY_SELECT
    def __init__(self):
        super().__init__()
        self._amount = 20  # Sacred Bark doubles to 40

    def on_use(self, targets) -> None:
        from engine.game_state import game_state

        self.queue_actions(
            [
                DealDamageAction(
                    damage=self.amount,
                    target=targets[0],
                    source=game_state.player,
                    damage_type=DamageType.MAGICAL,
                )
            ]
        )

@register("potion")
class FlexPotion(Potion):
    """Gain 5 Strength, lose equal amount at end of turn (10 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Flex Potion"

    def __init__(self):
        super().__init__()
        self._amount = 5  # Sacred Bark doubles to 10

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        # Apply Strength power
        actions = [
            ApplyPowerAction(power="Strength", target=game_state.player, amount=self.amount),
            ApplyPowerAction(power="StrengthDown", target=game_state.player, amount=self.amount, duration=1)  # This power should handle the strength loss at end of turn
        ]
        self.queue_actions(actions)

@register("potion")
class PowerPotion(Potion):
    """From 3 random Power cards, choose 1 to add to hand (cost 0)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Power Potion"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2

    def on_use(self, targets) -> None:
        self.queue_actions([ChooseAddRandomCardAction(
            selection_kind="discovery",
            pile='hand',
            total=3,
            card_type=CardType.POWER,
            cost_until_end_of_turn=0,
            copies=self.amount,
            must_select=False,
        )])

@register("potion")
class SkillPotion(Potion):
    """From 3 random Skill cards, choose 1 to add to hand (cost 0)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Skill Potion"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2

    def on_use(self, targets) -> None:
        self.queue_actions([ChooseAddRandomCardAction(
            selection_kind="discovery",
            pile='hand',
            total=3,
            card_type=CardType.SKILL,
            cost_until_end_of_turn=0,
            copies=self.amount,
            must_select=False,
        )])

@register("potion")
class SpeedPotion(Potion):
    """Gain 5 Dexterity, lose equal amount at end of turn (10 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Speed Potion"

    def __init__(self):
        super().__init__()
        self._amount = 5  # Sacred Bark doubles to 10

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        # Apply Dexterity power
        actions = [
            ApplyPowerAction(power="Dexterity", target=game_state.player, amount=self.amount),
            ApplyPowerAction(power="DexterityDown", target=game_state.player, amount=self.amount, duration=1)  # This power should handle the dexterity loss at end of turn
        ]
        self.queue_actions(actions)

@register("potion")
class StrengthPotion(Potion):
    """Gain 2 Strength (4 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Strength Potion"

    def __init__(self):
        super().__init__()
        self._amount = 2  # Sacred Bark doubles to 4

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="Strength", target=game_state.player, amount=self.amount)])

@register("potion")
class SwiftPotion(Potion):
    """Draw 3 cards (6 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Swift Potion"

    def __init__(self):
        super().__init__()
        self._amount = 3  # Sacred Bark doubles to 6

    def on_use(self, targets) -> None:
        self.queue_actions([DrawCardsAction(count=self.amount)])

@register("potion")
class WeakPotion(Potion):
    """Apply 3 Weak to target enemy (6 with Sacred Bark)"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Weak Potion"
    target_type = TargetType.ENEMY_SELECT
    def __init__(self):
        super().__init__()
        self._amount = 3  # Sacred Bark doubles to 6

    def on_use(self, targets) -> None:
        # Apply Weak to single target enemy
        self.queue_actions([ApplyPowerAction(power="Weak", target=targets[0], amount=self.amount, duration=self.amount)])

# Uncommon Potions
@register("potion")
class AncientPotion(Potion):
    """Gain 1 Artifact (2 with Sacred Bark)"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Ancient Potion"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="Artifact", target=game_state.player, amount=self.amount)])

@register("potion")
class BlessingOfTheForge(Potion):
    """Upgrade all cards in hand for this battle"""
    rarity = RarityType.COMMON
    category = "Global"
    name = "Blessing of the Forge"

    def __init__(self):
        super().__init__()

    def on_use(self, targets) -> None:
        from actions.card import UpgradeCardAction
        from engine.game_state import game_state
        
        # Upgrade all cards in hand
        actions = []
        for card in list(game_state.player.card_manager.get_pile("hand")):
            if card.can_upgrade():
                actions.append(UpgradeCardAction(card=card))
        
        self.queue_actions(actions)

@register("potion")
class DistilledChaos(Potion):
    """Auto-play top 3 cards from draw pile (6 with Sacred Bark)"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Distilled Chaos"

    def __init__(self):
        super().__init__()
        self._amount = 3  # Sacred Bark doubles to 6

    def on_use(self, targets) -> None:
        from actions.autoplay import PlayTopCardAction
        self.queue_actions([PlayTopCardAction() for _ in range(self.amount)])

@register("potion")
class DuplicationPotion(Potion):
    """Next card played twice (next 2 cards with Sacred Bark)"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Duplication Potion"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2 (number of cards to duplicate)

    def on_use(self, targets) -> None:
        # this is a power
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="Duplication", target=game_state.player, amount=self.amount)])

@register("potion")
class EssenceOfSteel(Potion):
    """Gain 4 Plated Armor (8 with Sacred Bark)"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Essence of Steel"

    def __init__(self):
        super().__init__()
        self._amount = 4  # Sacred Bark doubles to 8

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="PlatedArmor", target=game_state.player, amount=self.amount)])

@register("potion")
class GamblersBrew(Potion):
    """Discard any cards from hand, then draw equal amount"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Gambler's Brew"

    def __init__(self):
        super().__init__()

    def on_use(self, targets) -> None:
        self.queue_actions([GamblingChipAction()])

@register("potion")
class LiquidBronze(Potion):
    """Gain 3 Thorns (6 with Sacred Bark)"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Liquid Bronze"

    def __init__(self):
        super().__init__()
        self._amount = 3  # Sacred Bark doubles to 6

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="Thorns", target=game_state.player, amount=self.amount)])

@register("potion")
class LiquidMemories(Potion):
    """Choose 1 card from discard to hand (2 with Sacred Bark, cost 0)"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Liquid Memories"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2

    def on_use(self, targets) -> None:
        from actions.card import MoveCardAction
        from actions.display import InputRequestAction
        from engine.game_state import game_state
        from localization import LocalStr
        
        cards = game_state.player.card_manager.get_pile("discard_pile")
        amount = self.amount
        if not cards or amount <= 0:
            return
        options = [
            Option(name=card.display_name, actions=[
                MoveCardAction(card, src_pile="discard_pile", dst_pile="hand", cost_for_turn=0),
            ])
            for card in cards
        ]
        if len(options) <= amount:
            self.queue_actions([action for option in options for action in option.actions])
            return
        self.queue_actions([InputRequestAction(
            title=LocalStr("ui.choose_cards_to_move"),
            options=options,
            max_select=amount,
            must_select=True,
        )])

@register("potion")
class RegenPotion(Potion):
    """Gain 5 Regeneration (10 with Sacred Bark)"""
    rarity = RarityType.UNCOMMON
    category = "Global"
    name = "Regen Potion"

    def __init__(self):
        super().__init__()
        self._amount = 5  # Sacred Bark doubles to 10

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="Regeneration", target=game_state.player, amount=self.amount)])

@register("potion")
class SmokeBomb(Potion):
    """Escape non-boss combat without rewards"""
    rarity = RarityType.RARE
    category = "Global"
    name = "Smoke Bomb"

    def __init__(self):
        super().__init__()

    def on_use(self, targets) -> None:
        self.queue_actions([EscapeAction()])

    def can_use(self, targets) -> bool:
        from engine.game_state import game_state

        combat = game_state.current_combat
        return (super().can_use(targets) and combat is not None and not combat.combat_ended
                and not any(enemy.enemy_type == EnemyType.BOSS or enemy.has_power("Back Attack")
                            for enemy in combat.enemies))

# Rare Potions
@register("potion")
class FairyInABottle(Potion):
    """Heal 30% max HP when should die (60% with Sacred Bark) - Rare"""
    rarity = RarityType.RARE
    category = "Global"
    name = "Fairy in a Bottle"
    can_be_used_actively = False  # Only triggers on death

    def __init__(self):
        super().__init__()
        self._amount = 30  # Sacred Bark doubles to 60 (percentage)

    def can_use(self, targets) -> bool:
        """Only the lethal-damage resolver may use this passive potion."""
        return False

    def on_use(self, targets) -> None:
        player = targets[0]
        amount = max(1, int(player.max_hp * (self.amount / 100.0)))
        HealAction(target=player, amount=amount).execute()
        # Passive revival consumes this exact bottle, preserving slot order.
        for index, potion in enumerate(player.potions):
            if potion is self:
                del player.potions[index]
                break

@register("potion")
class FruitJuice(Potion):
    """Permanently gain 5 max HP (10 with Sacred Bark) - Rare"""
    rarity = RarityType.RARE
    category = "Global"
    name = "Fruit Juice"
    can_be_used_out_of_combat = True

    def __init__(self):
        super().__init__()
        self._amount = 5  # Sacred Bark doubles to 10

    def on_use(self, targets) -> None:
        from actions.combat import ModifyMaxHpAction
        self.queue_actions([ModifyMaxHpAction(amount=self.amount)])

@register("potion")
class SneckoOil(Potion):
    """Draw 5 cards (10 with Sacred Bark), randomize costs of cards in hand"""
    rarity = RarityType.RARE
    category = "Global"
    name = "Snecko Oil"

    def __init__(self):
        super().__init__()
        self._amount = 5  # Sacred Bark doubles to 10

    def on_use(self, targets) -> None:
        from actions.card import DrawCardsAction
        from engine.game_state import game_state
        
        # Draw cards
        actions = [
            DrawCardsAction(count=self.amount),
            LambdaAction(func=lambda: self.randomize_costs(game_state))
        ]
        self.queue_actions(actions)
    
    def randomize_costs(self, game_state):
        # Randomize costs of cards in hand (including newly drawn cards)
        for card in game_state.player.card_manager.get_pile("hand"):
            if card._cost >= 0:
                cost = get_rng("card_random").randint(0, 3)
                if cost != card._cost:
                    card.cost = cost
                    card.cost_until_end_of_turn = cost

@register("potion")
class CultistPotion(Potion):
    """Gain 1 Ritual (2 with Sacred Bark) - Rare"""
    rarity = RarityType.RARE
    category = "Global"
    name = "Cultist Potion"

    def __init__(self):
        super().__init__()
        self._amount = 1  # Sacred Bark doubles to 2

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        self.queue_actions([ApplyPowerAction(power="Ritual", target=game_state.player, amount=self.amount, duration=-1)])

@register("potion")
class EntropicBrew(Potion):
    """Fill all empty potion slots with random potions"""
    rarity = RarityType.RARE
    category = "Global"
    name = "Entropic Brew"
    can_be_used_out_of_combat = True

    def __init__(self):
        super().__init__()

    def can_use(self, targets) -> bool:
        from engine.game_state import game_state
        from events.we_meet_again import WeMeetAgain

        event = getattr(game_state.current_room, "triggered_event", None)
        return super().can_use(targets) and not isinstance(event, WeMeetAgain)

    def on_use(self, targets) -> None:
        from engine.game_state import game_state
        from utils.random import get_random_potion

        player = game_state.player
        if game_state.current_combat is not None:
            self.queue_actions([
                AddPotionAction(get_random_potion(characters=[player.namespace], limited=True),
                                allow_replace=False)
                for _ in range(player.potion_limit)
            ])
            return

        occupied_slots = len(player.potions)
        if self in player.potions:
            occupied_slots -= 1
        self.queue_actions([
            AddRandomPotionAction(player.character)
            for _ in range(player.potion_limit - occupied_slots)
        ])
