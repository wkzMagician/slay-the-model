"""
Event Relics
Relics obtained through events.
"""
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions
from typing import List, TYPE_CHECKING
from actions.base import Action, LambdaAction
from actions.card import AddCardAction, ChooseAddRandomCardAction
from actions.combat import GainBlockAction, GainEnergyAction, HealAction, DealDamageAction, ApplyPowerAction, ModifyMaxHpAction
# GainGoldAction imported lazily when needed to avoid circular import
from relics.base import Relic
from relics.global_relics.special import NeowsLament
from utils.types import CardType, RarityType
from utils.registry import register

if TYPE_CHECKING:
    from cards.base import Card

@register("relic")
class CultistHeadpiece(Relic):
    """CAW CAW CAWWWW!"""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    # This is a cosmetic relic with no effect
    # Implemented as a passive effect description

@register("relic")
class FaceOfCleric(Relic):
    """Raise your Max HP by 1 after each combat."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def on_combat_end(self):
        """Raise Max HP by 1 after combat"""
        from actions.combat import ModifyMaxHpAction
        from engine.game_state import game_state
        add_actions([ModifyMaxHpAction(amount=1)])
        return
@register("relic")
class GoldenIdol(Relic):
    """Enemies drop 25% more Gold."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def modify_gold_gained(self, base_gold: int) -> int:
        """Apply the bonus while an eligible gold reward is created."""
        from utils.compatible_random import float32, java_round_float

        return base_gold + java_round_float(float32(float32(base_gold) * 0.25))

@register("relic")
class BloodyIdol(Relic):
    """Whenever you gain Gold, heal 5 HP."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def on_gold_gained(self, gold_amount: int):
        """Heal 5 HP when gold is gained."""
        from engine.game_state import game_state
        player = game_state.player
        if player is None:
            return
        add_actions([HealAction(target=player, amount=5)])
        return
@register("relic")
class GremlinVisage(Relic):
    """Start each combat with 1 Weak."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def on_combat_start(self, floor: int):
        """Apply 1 Weak at start of combat"""
        actions = []
        for enemy in self.combat_enemies():
            actions.append(ApplyPowerAction(power="Weak", target=enemy, amount=1, duration=2))
        from engine.game_state import game_state
        add_actions(actions)
        return
@register("relic")
class MarkOfBloom(Relic):
    """You can no longer heal."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def modify_heal(self, base_heal: int) -> int:
        """Completely prevent healing."""
        return 0

@register("relic")
class MutagenicStrength(Relic):
    """Start each combat with 3 Strength that is lost at end of your turn."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def on_combat_start(self, floor: int):
        """Gain 3 Strength at combat start (will be removed at turn end)"""
        from engine.game_state import game_state
        player = game_state.player
        if player is None:
            return
        add_actions([ApplyPowerAction(power="Strength", target=player, amount=3)])
        return
    def on_player_turn_end(self):
        """Remove all Strength at turn end"""
        from actions.combat import RemovePowerAction
        # Remove all gained Strength (would need to track amount gained)
        # Simplified: remove 3 Strength
        from engine.game_state import game_state
        player = game_state.player
        assert game_state.current_combat is not None
        if game_state.current_combat.combat_state.combat_turn == 1 and player is not None:
            add_actions([ApplyPowerAction(power="Strength", target=player, amount=-3)])
            return
        else:
            return
@register("relic")
class Necronomicon(Relic):
    """The first Attack played each turn that costs 2 or more is played twice. When you take this Relic, become Cursed."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT
        self.double_attack_played = False

    def on_player_turn_start(self):
        """The first costly attack of each turn can be replayed."""
        self.double_attack_played = False

    def _attack_cost_paid(self, card) -> int:
        from cards.base import COST_X

        if getattr(card, "_cost", None) == COST_X:
            return int(getattr(card, "_x_cost_energy", 0) or 0)
        return int(card.cost or 0)

    def on_card_play(self, card, targets):
        """Play the first Attack that cost 2 or more a second time."""
        if self.double_attack_played or card.card_type != CardType.ATTACK:
            return
        if self._attack_cost_paid(card) < 2:
            return
        self.double_attack_played = True
        from actions.autoplay import queue_replay
        queue_replay(card)
@register("relic")
class NilrysCodex(Relic):
    """At end of each turn, you can choose 1 of 3 random Cards to shuffle into your Drawpile."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def on_player_turn_end(self):
        from engine.game_state import game_state
        from engine.game_state import game_state
        add_actions([ChooseAddRandomCardAction(pile='draw_pile', namespace=game_state.player.namespace)])
        return
@register("relic")
class Enchiridion(Relic):
    """At start of each combat, add a random Power to your hand. It costs 0 Energy until end of turn."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT
        self._opening_power: Card | None = None

    def on_combat_start_pre_draw(self, floor: int):
        from engine.game_state import game_state
        from utils.random import get_random_card

        self._opening_power = None
        card = get_random_card(
            namespaces=[game_state.player.namespace], card_types=[CardType.POWER], pool_kind="combat"
        )
        if card is None:
            return
        if card._cost >= 0:
            self._opening_power = card
            card.cost_until_end_of_turn = 0
        # The pre-battle grant precedes queued pre-draw selections such as Toolbox.
        add_action(AddCardAction(card, dest_pile="hand"), to_front=True)

    def on_player_turn_start(self):
        if self._opening_power is not None:
            # The initial turn start clears cost overrides before it publishes this hook.
            self._opening_power.cost_until_end_of_turn = 0

    def on_player_turn_end(self):
        self._clear_opening_cost()

    def on_combat_end(self):
        self._clear_opening_cost()

    def _clear_opening_cost(self):
        if self._opening_power is not None:
            self._opening_power.cost_until_end_of_turn = None
            self._opening_power = None

@register("relic")
class NlothHungryFace(Relic):
    """The next non-boss chest you open is empty."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT
        self.chest_consumed = False

    def should_empty_chest(self, chest_type: str | None = None) -> bool:
        """The next non-boss chest opened by player is empty."""
        if self.chest_consumed:
            return False
        if chest_type == "boss":
            return False
        self.chest_consumed = True
        return True

@register("relic")
class OddMushroom(Relic):
    """When Vulnerable, take 25% more damage rather than 50%."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT
    
    def modify_damage_taken(self, base_damage: int, source=None, damage_type: str = "direct") -> int:
        """Reduce Vulnerable damage from 50% to 25%."""
        from engine.game_state import game_state

        player = getattr(game_state, "player", None)
        if not player:
            return base_damage

        for power in getattr(player, "powers", []):
            if getattr(power, "name", "") == "Vulnerable":
                # Vulnerable multiplier has already been applied (x1.5).
                # Convert to x1.25 by multiplying by 5/6.
                return int(base_damage * 5 / 6)
        return base_damage

@register("relic")
class SsserpentHead(Relic):
    """Whenever you enter an Event room, gain 50 Gold."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    # This hook into room entry events

@register("relic")
class WarpedTongs(Relic):
    """At start of your turn, Upgrade a random Card in your hand for rest of combat."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT
        
    def on_player_turn_post_draw(self):
        add_action(LambdaAction(self._upgrade_hand_card))

    @staticmethod
    def _upgrade_hand_card() -> None:
        from actions.card import UpgradeCardAction
        from engine.game_state import game_state

        candidates = [
            card for card in game_state.player.card_manager.get_pile("hand")
            if card.card_type != CardType.STATUS and card.can_upgrade()
        ]
        if candidates:
            get_rng("shuffle").shuffle(candidates)
            UpgradeCardAction(candidates[0]).execute()

@register("relic")
class RedMask(Relic):
    """At start of each combat, apply 1 Weakness to ALL enemies."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def on_combat_start(self, floor: int):
        """Apply 1 Weak to all enemies at start of combat"""
        actions = []
        for enemy in self.combat_enemies():
            actions.append(ApplyPowerAction(power="Weak", target=enemy, amount=1, duration=2))
        from engine.game_state import game_state
        add_actions(actions)
        return
@register("relic")
class NlothGift(Relic):
    """Triples chance of receiving rare Cards as monster rewards."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT

    def modifies_card_reward_rare_chance(self) -> bool:
        """Marker hook for get_random_card_reward."""
        return True


@register("relic")
class SpiritPoop(Relic):
    """Obtained from Bonfire Spirits when sacrificing a Curse."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.EVENT
    
    # This is a cosmetic relic with no gameplay effect
    # It represents a curse "reward" from spirits
