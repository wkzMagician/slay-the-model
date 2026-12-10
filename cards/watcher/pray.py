from actions.card import AddCardAction
from actions.watcher import GainMantraAction
from cards.base import Card
from cards.colorless.insight import Insight
from engine.runtime_api import add_actions
from utils.registry import register
from utils.types import CardType, PilePosType, RarityType, TargetType


@register("card")
class Pray(Card):
    card_type = CardType.SKILL
    target_type = TargetType.SELF
    rarity = RarityType.UNCOMMON
    base_cost = 1
    base_magic = {"mantra": 3}
    upgrade_magic = {"mantra": 4}
    text_name = "Pray"
    text_description = "Gain {magic.mantra} Mantra. Shuffle an Insight into your draw pile."

    def on_play(self, targets=[]):
        add_actions([
            GainMantraAction(self.get_magic_value("mantra")),
            AddCardAction(Insight(), dest_pile="draw_pile", position=PilePosType.RANDOM),
        ])
