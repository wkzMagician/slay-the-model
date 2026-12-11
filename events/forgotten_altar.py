"""Event: Forgotten Altar - Act 2 Event

Trade Golden Idol for Bloody Idol, or sacrifice Max HP.
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from typing import cast

from events.base_event import Event, relic_or_circlet
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import AddCardAction
from actions.reward import AddRelicAction
from actions.combat import ModifyMaxHpAction as ModifyMaxHPAction, LoseHPAction
from localization import LocalStr
from utils.option import Option
from utils.compatible_random import float32, java_round_float
from engine.game_state import game_state
from cards.colorless import Decay
from relics.base import Relic
from relics.global_relics.event import GoldenIdol, BloodyIdol


@register_event(category='event', event_id='forgotten_altar', acts=[2], weight=100)
class ForgottenAltar(Event):
    """Forgotten Altar - Golden Idol trade or Max HP sacrifice."""

    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.forgotten_altar.description'
        ))
        
        # Check if player has Golden Idol
        golden_idol = next((cast(Relic, r) for r in game_state.player.relics if isinstance(r, GoldenIdol)), None)
        
        # HP sacrifice percentage
        hp_percent = 0.35 if game_state.ascension >= 15 else 0.25
        hp_loss = java_round_float(float32(game_state.player.max_hp * float32(hp_percent)))
        
        # Build options
        options = []
        
        if golden_idol is not None:
            reward = relic_or_circlet(BloodyIdol())
            trade = reward.idstr == "BloodyIdol"
            options.append(Option(
                name=LocalStr('events.forgotten_altar.offer_golden_idol'),
                detail=(LocalStr('events.forgotten_altar.offer_golden_idol_detail') if trade
                        else LocalStr('events.obtain_relic', relic=reward.local("name"))),
                actions=[AddRelicAction(reward, replacing=golden_idol if trade else None)]
            ))
        
        options.extend([
            Option(
                name=LocalStr('events.forgotten_altar.sacrifice'),
                detail=LocalStr('events.forgotten_altar.sacrifice_detail', amount=hp_loss),
                actions=[
                    ModifyMaxHPAction(amount=5),
                    LoseHPAction(amount=hp_loss)
                ]
            ),
            Option(
                name=LocalStr('events.forgotten_altar.desecrate'),
                detail=LocalStr('events.forgotten_altar.desecrate_detail'),
                actions=[AddCardAction(card=Decay())]
            ),
        ])
        
        actions.append(InputRequestAction(
            title=LocalStr('events.forgotten_altar.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
