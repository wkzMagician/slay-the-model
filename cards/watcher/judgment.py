from actions.combat_damage import DefeatEnemyAction
from cards.base import Card
from engine.runtime_api import add_action
from typing import List
from utils.registry import register
from utils.types import CardType, DamageType, RarityType, TargetType

@register("card")
class Judgment(Card):
    card_type = CardType.SKILL
    target_type = TargetType.SELF
    rarity = RarityType.RARE
    target_type = TargetType.ENEMY_SELECT
    base_cost = 1
    base_magic = {"threshold": 30}
    upgrade_magic = {"threshold": 40}
    text_name = "Judgment"
    text_description = "If the enemy has {magic.threshold} HP or less, it dies."

    def on_play(self, targets: List = []):
        from engine.game_state import game_state

        target = targets[0] if targets else None
        if target is not None and game_state.player is not None:
            add_action(DefeatEnemyAction(
                target, source=game_state.player, card=self, threshold=self.get_magic_value("threshold"),
                damage_type=DamageType.HP_LOSS,
            ))
