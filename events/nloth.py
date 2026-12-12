"""Event: N'loth - Act 2 Shrine Event

Trade a relic for N'loth's Gift (50% chance to duplicate obtained cards).
"""
from engine.random_streams import get_rng
from engine.runtime_api import add_actions

from typing import cast

from relics.base import Relic

from events.base_event import Event, relic_or_circlet
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.reward import AddRelicAction, LoseRelicAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from relics.global_relics.event import NlothGift


@register_event(category='special', event_id='nloth', acts=[2], weight=100)
class Nloth(Event):
    """N'loth - trade a relic for N'loth's Gift (50% chance to duplicate obtained cards)."""
    
    def __init__(self):
        super().__init__()
        self.offered_relics: list[Relic] = []
        player = game_state.player
        if player is not None and len(player.relics) >= 2:
            relics = list(cast(list[Relic], player.relics))
            get_rng("misc").shuffle(relics)
            self.offered_relics = relics[:2]
    
    @classmethod
    def can_appear(cls) -> bool:
        """Only appears if player has 2+ relics."""
        return len(game_state.player.relics) >= 2
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.nloth.description'
        ))
        
        # Build options - each offered relic as separate choice
        options = []
        reward = relic_or_circlet(NlothGift())
        trade = reward.idstr == "NlothGift"
        
        for relic in self.offered_relics:
            # Get relic display name
            relic_name = relic.local("name")
            
            options.append(Option(
                name=LocalStr('events.nloth.trade', relic=relic_name),
                detail=LocalStr('events.nloth.trade_detail', relic=relic_name) if trade
                    else LocalStr('events.obtain_relic', relic=reward.local("name")),
                actions=[
                    *([LoseRelicAction(relic=relic)] if trade else []),
                    AddRelicAction(reward),
                ]
            ))
        
        # Leave option
        options.append(Option(
            name=LocalStr('events.nloth.leave'),
            detail=LocalStr('events.no_effect'),
            actions=[]
        ))
        
        actions.append(InputRequestAction(
            title=LocalStr('events.nloth.title'),
            options=options
        ))
        
        self.end_event()
        add_actions(actions)
