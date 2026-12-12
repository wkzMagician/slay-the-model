from actions.combat import GainBlockAction
from cards.base import Card
import engine.game_state as game_state_module
from engine.runtime_api import add_action
from engine.messages import DamageResolvedMessage
from engine.subscriptions import MessagePriority, subscribe
from typing import List
from utils.registry import register
from utils.types import CardType, RarityType, TargetType


@register("card")
class Wallop(Card):
    card_type = CardType.ATTACK
    target_type = TargetType.ENEMY_SELECT
    rarity = RarityType.UNCOMMON
    base_cost = 2
    base_damage = 9
    upgrade_damage = 12
    text_name = "Wallop"
    text_description = "Deal {damage} damage. Gain Block equal to damage dealt."


    @subscribe(DamageResolvedMessage, priority=MessagePriority.REACTION)
    def on_damage_resolved(self, result: DamageResolvedMessage):
        if result.card is self and result.hp_lost > 0:
            add_action(GainBlockAction(result.hp_lost, target=game_state_module.game_state.player))
