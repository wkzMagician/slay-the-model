"""
Boss Global Relics
Global relics available at boss rarity.
"""
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions
from typing import List
from actions.base import Action, LambdaAction
from actions.card import AddCardAction, ChooseRemoveCardAction, DrawCardsAction, RemoveCardAction, ChooseTransformAndUpgradeAction
from actions.combat import GainBlockAction, GainEnergyAction, HealAction, DealDamageAction, ApplyPowerAction
from powers.definitions.confused import ConfusedPower
from powers.definitions.strength import StrengthPower
from cards.colorless.curse_of_the_bell import CurseOfTheBell
from relics.base import Relic
from relics.character.ironclad import BlackBlood, MarkOfPain
from utils.types import CombatType, RarityType
from utils.registry import register

# NOTE: AddRandomRelicAction must be imported lazily inside methods
# to avoid circular import between actions.reward -> relics.base -> relics.global_relics.boss

@register("relic")
class SneckoEye(Relic):
    """Draw 2 additional cards each turn. Start each combat Confused."""

    # The legacy turn hook supplies these draws, but original masterHandSize
    # already includes them when computing excess innate/bottled draws.
    opening_hand_size_bonus = 2
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS

    def on_combat_start_pre_draw(self, floor: int):
        """Start each combat confused"""
        from engine.game_state import game_state
        player = game_state.player
        if player is None:
            return
        add_actions([ApplyPowerAction(ConfusedPower(amount=0, owner=player), player)])
        return
    def on_player_turn_start(self):
        """Draw 2 additional cards at start of turn"""
        from engine.game_state import game_state
        add_actions([DrawCardsAction(count=2)])
        return
@register("relic")
class Astrolabe(Relic):
    """Upon pickup, choose and Transform 3 Cards, then Upgrade them."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_obtain(self):
        from engine.game_state import game_state
        add_actions([ChooseTransformAndUpgradeAction(pile="deck", amount=3)])
        return
@register("relic")
class BlackStar(Relic):
    """Elites drop an additional Relic when defeated."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_elite_victory(self):
        """Drop an additional random relic when defeating an elite."""
        from actions.reward import AddEliteRelicAction

        return [AddEliteRelicAction(non_campfire=True)]
@register("relic")
class BustedCrown(Relic):
    """Gain 1 Energy at start of each turn. On Card Reward screens, you have 2 fewer Cards to choose from."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
@register("relic")
class CallingBell(Relic):
    """Upon pickup, obtain a unique Curse and 3 Relics."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
        
    def on_obtain(self):
        # Lazy import to avoid circular dependency
        from actions.reward import AddRandomRelicAction
        from engine.game_state import game_state
        add_actions(
        [
            AddCardAction(CurseOfTheBell(), "deck"),
            AddRandomRelicAction([RarityType.COMMON]),
            AddRandomRelicAction([RarityType.UNCOMMON]),
            AddRandomRelicAction([RarityType.RARE])
        ]
        )
        return

@register("relic")
class CoffeeDripper(Relic):
    """Gain 1 Energy at start of each turn. You can no longer Rest at Rest Sites."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
    # Implement logic in RestRoom

@register("relic")
class CursedKey(Relic):
    """Gain 1 Energy at start of each turn. Whenever you open a non-boss chest, obtain a Curse."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
    def on_chest_open(self, chest_type: str | None = None):
        """Gain a Curse when opening a non-boss chest."""
        if chest_type == "boss":
            return
        from engine.card_pools import CURSE_TRANSFORM_IDS, definitions

        index = get_rng("card").randint(0, len(CURSE_TRANSFORM_IDS) - 1)
        curse = definitions()[CURSE_TRANSFORM_IDS[index]].make_card()
        return AddCardAction(curse, "deck")
@register("relic")
class Ectoplasm(Relic):
    """Gain 1 Energy at start of each turn. You can no longer gain Gold."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
@register("relic")
class EmptyCage(Relic):
    """Upon pickup, remove 2 Cards from your Deck."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_obtain(self):
        from engine.game_state import game_state
        add_actions([ChooseRemoveCardAction("deck", 2, purgeable_only=True, auto_select_all=True)])
        return
@register("relic")
class FusionHammer(Relic):
    """Gain 1 Energy at start of each turn. You can no longer Smith at Rest Sites."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
    # Implement logic in RestRoom

@register("relic")
class PandorasBox(Relic):
    """Transform all Strikes and Defends."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_obtain(self) -> None:
        from engine.card_pools import (
            STARTER_DEFEND_IDS, STARTER_STRIKE_IDS, TIERS, current_pools, definitions, original_id,
        )
        from engine.game_state import game_state

        player = game_state.player
        starter_ids = STARTER_STRIKE_IDS | STARTER_DEFEND_IDS
        removed = [card for card in player.deck if original_id(card) in starter_ids]
        if not removed:
            return

        pool = current_pools().source
        candidates = [card_id for tier in TIERS for card_id in pool[(player.namespace, tier)]]
        if not candidates:
            return

        rng = get_rng("card_random")
        records = definitions()
        replacements = [records[rng.choice(candidates)].make_card() for _ in removed]
        add_actions([
            *[RemoveCardAction(card, "deck") for card in removed],
            *[AddCardAction(card, dest_pile="deck") for card in replacements],
        ], to_front=True)


@register("relic")
class PhilosophersStone(Relic):
    """Gain 1 Energy at start of each turn. ALL enemies start with 1 Strength."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS

    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
    def on_combat_start(self, floor: int):
        actions = []
        from engine.game_state import game_state
        assert game_state.current_combat is not None
        for enemy in game_state.current_combat.enemies:
            if enemy.hp > 0:
                actions.append(ApplyPowerAction(StrengthPower(amount=1, owner=enemy), enemy))

        from engine.game_state import game_state

        add_actions(actions)

        return
    def on_spawn_monster(self, monster, player):
        if monster is None or getattr(monster, "hp", 0) <= 0:
            return
        add_actions([ApplyPowerAction(StrengthPower(amount=1, owner=monster), monster)])
        return

@register("relic")
class RunicDome(Relic):
    """Gain 1 Energy at start of each turn. You can no longer see enemy Intents."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS

    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
    # Hidden intent logic implemented in engine/combat.py:
    # - _print_combat_state(): skips printing intention info
    # - execute_enemy_phase(): skips printing "Enemy intends to" message

@register("relic")
class RunicPyramid(Relic):
    """At the end of your turn, you no longer discard your hand."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    # Implemented in engine/combat.py - hand discard is skipped if player has this relic

@register("relic")
class SacredBark(Relic):
    """Double effectiveness of most Potions."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS

    # Implement in potion

@register("relic")
class SlaversCollar(Relic):
    """During Boss and Elite combats, gain 1 Energy at the start of your turn."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS

    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        # Get current combat
        from engine.game_state import game_state
        combat = game_state.current_combat
        assert combat is not None
        if combat.combat_type != CombatType.NORMAL:
            from engine.game_state import game_state
            add_actions([GainEnergyAction(energy=1)])
            return
        return
@register("relic")
class Sozu(Relic):
    """Gain 1 Energy at start of each turn. You can no longer obtain Potions."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS

    def on_player_turn_start(self):
        """Gain 1 Energy at start of each turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return
@register("relic")
class TinyHouse(Relic):
    """Obtain 1 Potion. Gain 50 Gold. Raise your Max HP by 5. Obtain 1 Card. Upgrade 1 Random Card."""
    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS
    
    def on_obtain(self):
        from actions.reward import AddRandomPotionAction, AddGoldAction
        from actions.combat import ModifyMaxHpAction
        from actions.card import ChooseObtainCardAction, UpgradeRandomCardAction
        from engine.game_state import game_state

        namespace = game_state.player.namespace
        add_actions([
            UpgradeRandomCardAction(selection_kind="shuffle"),
            ModifyMaxHpAction(amount=5),
            AddGoldAction(amount=50),
            AddRandomPotionAction(namespace, uniform=True, rng_domain="misc"),
            ChooseObtainCardAction(total=3, namespace=namespace, encounter_type="normal", use_rolling_offset=True),
        ])

@register("relic")
class VelvetChoker(Relic):
    """Gain 1 Energy at start of each turn. You cannot play more than 6 Cards per turn."""
    counter_limit = 6
    counter_kind = "cards"

    def counter_value(self) -> int | None:
        combat = self._display_combat()
        if combat is None or combat.combat_state.current_phase not in ("player_start", "player_action"):
            return None
        return combat.combat_state.turn_cards_played

    
    def __init__(self):
        super().__init__()
        self.rarity = RarityType.BOSS

    def on_player_turn_start(self):
        """Gain Energy at start of turn"""
        from engine.game_state import game_state
        add_actions([GainEnergyAction(energy=1)])
        return

    def allows_card_play(self, card):
        """At most 6 cards can be played each turn."""
        from engine.game_state import game_state

        combat = game_state.current_combat
        if combat is not None and combat.combat_state.turn_cards_played >= 6:
            return False, "Velvet Choker restriction (max 6 cards per turn)"
        return True, None

