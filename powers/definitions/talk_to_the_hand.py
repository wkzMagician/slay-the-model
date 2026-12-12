from actions.combat import GainBlockAction
from engine.runtime_api import add_action
from powers.base import Power
from utils.registry import register
from engine.messages import DamageResolvedMessage
from engine.subscriptions import MessagePriority, subscribe
from utils.types import DamageType

@register("power")
class TalkToTheHandPower(Power):
    name = "Talk to the Hand"
    description = "Whenever you attack this enemy, gain {amount} Block."
    is_buff = False

    @subscribe(DamageResolvedMessage, priority=MessagePriority.REACTION)
    def on_damage_resolved(self, result: DamageResolvedMessage):
        from engine.game_state import game_state

        player = game_state.player
        if (
            player is not None and self.owner is result.target and result.source is player
            and result.target is not player and result.damage_type == DamageType.PHYSICAL
        ):
            add_action(GainBlockAction(self.amount, target=player, source=result.card, card=result.card))
