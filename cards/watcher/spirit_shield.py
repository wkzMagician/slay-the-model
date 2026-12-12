from actions.combat import GainBlockAction
from cards.base import Card
import engine.game_state as game_state_module
from engine.runtime_api import add_action
from typing import List
from utils.dynamic_values import resolve_card_block
from utils.registry import register
from utils.types import CardType, RarityType, TargetType


@register("card")
class SpiritShield(Card):
    card_type = CardType.SKILL
    target_type = TargetType.SELF
    rarity = RarityType.RARE
    base_cost = 2
    base_magic = {"per_card": 3}
    upgrade_magic = {"per_card": 4}
    text_name = "Spirit Shield"
    text_description = "Gain Block equal to {magic.per_card} for each card in your hand."

    @property
    def block(self) -> int:
        player = game_state_module.game_state.player
        if player is None:
            return 0
        hand = player.card_manager.get_pile("hand")
        count = sum(1 for card in hand if card is not self)
        return count * self.get_magic_value("per_card")

    def on_play(self, targets: List = []):
        player = game_state_module.game_state.player
        add_action(GainBlockAction(block=resolve_card_block(self), target=player, card=self))
