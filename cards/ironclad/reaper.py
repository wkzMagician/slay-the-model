"""Ironclad Rare Attack card - Reaper."""
from actions.combat_cards import AttackAction
from actions.combat_damage import HealFromDamageAction
from cards.base import Card
from engine.runtime_api import add_actions
from entities.creature import Creature
from utils.dynamic_values import attack_base_damage
from utils.registry import register
from utils.types import CardType, RarityType, TargetType


@register("card")
class Reaper(Card):
    """Deal damage to ALL enemies, heal for unblocked damage"""

    card_type = CardType.ATTACK
    rarity = RarityType.RARE
    target_type = TargetType.ENEMY_ALL

    base_cost = 2
    base_damage = 4
    base_exhaust = True

    upgrade_damage = 5

    def on_play(self, targets: list[Creature] | None = None):
        from engine.game_state import game_state

        player = game_state.player
        if player is None or not targets:
            return

        heal = HealFromDamageAction(player)
        attacks = [
            AttackAction(
                damage=attack_base_damage(self), target=target, source=player, card=self,
                cancel_on_source_death=False, heal_from_damage=heal,
            )
            for target in targets
        ]
        add_actions([*attacks, heal])
