"""Event: Bonfire Spirits - Shrine Event (All Acts)

Sacrifice a card to the spirits for rewards based on card rarity.
- Basic: Nothing
- Common: Heal 5 HP
- Uncommon: Full heal
- Rare: +10 Max HP + Full heal
- Curse: Receive Spirit Poop relic
"""
from engine.runtime_api import add_action, add_actions, publish_message, request_input, set_terminal_state

from localization import t
from engine.card_pools import purgeable_deck_cards
from events.base_event import Event, relic_or_circlet
from events.event_pool import register_event
from actions.display import InputRequestAction, DisplayTextAction
from actions.card import RemoveCardAction
from actions.combat import HealAction, ModifyMaxHpAction
from actions.reward import AddRelicAction
from localization import LocalStr
from utils.option import Option
from engine.game_state import game_state
from utils.types import RarityType


@register_event(category='special', event_id='bonfire_spirits', acts='shared', weight=100)
class BonfireSpirits(Event):
    """Bonfire Spirits - sacrifice card for reward by rarity."""
    
    def trigger(self) -> None:
        actions = []
        
        # Display event description
        actions.append(DisplayTextAction(
            text_key='events.bonfire_spirits.description'
        ))
        
        # Build options based on cards in deck
        card_options = []
        player = game_state.player
        
        if player and player.card_manager:
            for card in purgeable_deck_cards(player, exclude_bottled=True):
                # Determine reward based on card rarity
                reward_actions = [RemoveCardAction(card=card, src_pile='deck')]
                relic_reward = None
                
                if card.rarity == RarityType.STARTER:
                    # Basic: Nothing happens
                    pass
                elif card.rarity in (RarityType.COMMON, RarityType.SPECIAL):
                    # Common: Heal 5 HP
                    reward_actions.append(HealAction(amount=5))
                elif card.rarity == RarityType.UNCOMMON:
                    # Uncommon: Full heal
                    max_hp = player.max_hp
                    reward_actions.append(HealAction(amount=max_hp))
                elif card.rarity == RarityType.RARE:
                    # Rare: +10 Max HP + Full heal
                    reward_actions.append(ModifyMaxHpAction(amount=10))
                    # Full heal after max HP increase
                    reward_actions.append(HealAction(amount=player.max_hp + 10))
                elif card.rarity == RarityType.CURSE:
                    # Curse: Spirit Poop relic
                    from relics.global_relics.event import SpiritPoop
                    relic_reward = relic_or_circlet(SpiritPoop())
                    reward_actions.append(AddRelicAction(relic=relic_reward))
                
                reward_key = {
                    RarityType.COMMON: 'common', RarityType.UNCOMMON: 'uncommon',
                    RarityType.RARE: 'rare', RarityType.SPECIAL: 'common', RarityType.CURSE: 'curse',
                }.get(card.rarity, 'basic')
                detail_key = 'events.bonfire_spirits.' + reward_key + '_detail'
                detail = (LocalStr(detail_key, relic=relic_reward.local("name"))
                          if relic_reward is not None else LocalStr(detail_key))
                card_options.append(Option(
                    name=LocalStr(f'{card.display_name} ({t("ui.rarity." + card.rarity.name.lower(), default=card.rarity.name)})'),
                    detail=detail,
                    actions=reward_actions
                ))
        
        if card_options:
            actions.append(InputRequestAction(
                title=LocalStr('events.bonfire_spirits.offer'),
                options=card_options,
                must_select=True,
            ))
        
        self.end_event()
        add_actions(actions)
