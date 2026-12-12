from actions.combat_status import ApplyPowerAction
from cards.base import Card
import engine.game_state as game_state_module
from engine.runtime_api import add_action
from powers.definitions.swivel import SwivelPower
from typing import List
from utils.registry import register
from utils.types import CardType, RarityType, TargetType


@register("card")
class Swivel(Card):
    card_type = CardType.SKILL
    target_type = TargetType.SELF
    rarity = RarityType.UNCOMMON
    base_cost = 2
    base_block = 8
    upgrade_block = 11
    text_name = "Swivel"
    text_description = "Gain {block} Block. Your next Attack costs 0."

    def on_play(self, targets: List = []):
        super().on_play(targets)
        player = game_state_module.game_state.player
        add_action(ApplyPowerAction(SwivelPower(amount=1, owner=player), player))
