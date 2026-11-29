"""
Neo blessing event.
"""
from engine.card_pools import CURSE_TRANSFORM_IDS, definitions
from engine.random_streams import StreamRandom, current_streams, get_rng
from engine.runtime_api import add_action, add_actions, set_terminal_state
from utils.result_types import GameTerminalState
from events.event_pool import register_event
from actions.base import Action, LambdaAction
from actions.card import AddCardAction, ChooseAddRandomCardAction, ChooseRemoveCardAction, ChooseTransformCardAction, ChooseUpgradeCardAction
from actions.display import DisplayTextAction, InputRequestAction
from actions.reward import AddGoldAction, AddRandomPotionAction, AddRandomRelicAction, AddRelicByNameAction, LoseGoldAction, LoseRelicAction
from actions.combat import ModifyMaxHpAction, LoseHPAction
from engine.game_state import game_state
from engine.game_stats import game_stats
from events.base_event import Event
from localization import LocalStr
from utils.option import Option
from utils.random import get_random_card
from utils.types import RarityType


@register_event(
    category="excluded",
    event_id="neo_blessing",
    acts='shared',
    weight=0,  # Neo event is special, never randomly selected
    is_unique=False
)
class NeoEvent(Event):
    """Neo blessing event - special starting event"""

    def trigger(self) -> None:
        """Trigger Neo blessing selection"""
        actions = []

        # Display welcome message
        actions.append(DisplayTextAction(
            text_key="events.neo.welcome"
        ))

        # Check if player has reached boss before
        if game_state.run_history.get("reached_exordium_boss", False):
            four_blessing_actions = self._show_four_blessings()
            if four_blessing_actions:
                actions.extend(four_blessing_actions)
        else:
            basic_blessing_actions = self._show_basic_blessings()
            if basic_blessing_actions:
                actions.extend(basic_blessing_actions)

        # Execute actions using global queue
        result = game_state.drive_actions()
        if isinstance(result, GameTerminalState):
            set_terminal_state(result)
            return

        # End event after selection
        self.end_event()

        if actions:
            add_actions(actions)
    
    def _show_basic_blessings(self):
        """Show basic blessing options (first run)"""
        max_hp_small_increase = game_stats.neow_max_hp_small_increases.get(game_state.player.character, 0)
        
        options = [
            Option(
                name=LocalStr("blessing.max_hp_option", amount=max_hp_small_increase),
                actions=[ModifyMaxHpAction(amount=max_hp_small_increase)]
            ),
            Option(
                name=LocalStr("blessing.neow_option"),
                actions=[AddRelicByNameAction(relic_id="NeowsLament")]
            )
        ]
        
        game_state.action_queue.add_action(
            InputRequestAction(
                title=LocalStr("ui.choose_blessings"),
                options=options
            )
        )

    def _grant_random_rare_card(self) -> None:
        card = get_random_card(
            namespaces=[game_state.player.namespace], rarities=[RarityType.RARE],
            rng=get_rng("neow"), pool_kind="current",
        )
        if card is not None:
            add_action(AddCardAction(card, dest_pile="deck"), to_front=True)

    def _activate_cursed_blessing(self, benefit: Action) -> None:
        # Open the benefit or build its selection before the curse enters the deck.
        benefit.execute()
        curse_id = get_rng("card").choice(CURSE_TRANSFORM_IDS)
        add_action(AddCardAction(definitions()[curse_id].make_card(), dest_pile="deck"), to_front=True)
    
    def _show_four_blessings(self):
        """Build the advanced blessing menu from its dedicated stream."""
        streams = current_streams()
        rng = streams.neow_rng = StreamRandom(streams.seed)
        max_hp_small_increase = game_stats.neow_max_hp_small_increases.get(game_state.player.character, 0)
        max_hp_large_increase = game_stats.neow_max_hp_large_increases.get(game_state.player.character, 0)
        max_hp_small_decrease = game_stats.neow_max_hp_small_decreases.get(game_state.player.character, 0)
        damage_taken = (game_state.player.hp // 10) * 3
        
        # Card blessings
        card_blessings = [
            Option(
                name=LocalStr("blessing.choose_card_option"),
                actions=[ChooseAddRandomCardAction(pile="deck", total=3, namespace=game_state.player.namespace, rarity=None, selection_kind="neow")]
            ),
            Option(
                name=LocalStr("blessing.random_rare_card_option"),
                actions=[LambdaAction(self._grant_random_rare_card)]
            ),
            Option(
                name=LocalStr("blessing.remove_card_option"),
                actions=[ChooseRemoveCardAction(pile="deck", amount=1)]
            ),
            Option(
                name=LocalStr("blessing.upgrade_card_option"),
                actions=[ChooseUpgradeCardAction(pile="deck", amount=1)]
            ),
            Option(
                name=LocalStr("blessing.transform_card_option"),
                actions=[ChooseTransformCardAction(pile="deck", amount=1)]
            ),
            Option(
                name=LocalStr("blessing.uncommon_colorless_option"),
                actions=[ChooseAddRandomCardAction(pile="deck", total=3, namespace="colorless", rarity=RarityType.UNCOMMON, selection_kind="neow")]
            ),
        ]
        
        # Non-card blessings
        non_card_blessings = [
            Option(
                name=LocalStr("blessing.three_random_potions_option"),
                actions=[
                    AddRandomPotionAction(character=game_state.player.character),
                    AddRandomPotionAction(character=game_state.player.character)
                ]
            ),
            Option(
                name=LocalStr("blessing.random_common_relic_option"),
                actions=[AddRandomRelicAction(rarities=[RarityType.COMMON])]
            ),
            Option(
                name=LocalStr("blessing.max_hp_option", amount=max_hp_small_increase),
                actions=[ModifyMaxHpAction(amount=max_hp_small_increase)]
            ),
            Option(
                name=LocalStr("blessing.neow_option"),
                actions=[AddRelicByNameAction(relic_id="NeowsLament")]
            ),
            Option(
                name=LocalStr("blessing.receive_100_gold_option"),
                actions=[AddGoldAction(amount=100)]
            ),
        ]
        
        # Disadvantage blessings
        disadvantage_blessings = [
            Option(
                name=LocalStr("blessing.lose_max_hp_option", amount=max_hp_small_decrease),
                actions=[ModifyMaxHpAction(amount=-max_hp_small_decrease)]
            ),
            Option(
                name=LocalStr("blessing.lose_all_gold_option"),
                actions=[LoseGoldAction(amount=game_state.player.gold)]
            ),
            Option(
                name=LocalStr("blessing.obtain_curse_option"),
                actions=[]
            ),
            Option(
                name=LocalStr("blessing.take_damage_option", amount=damage_taken),
                actions=[LoseHPAction(amount=damage_taken)]
            ),
        ]
        
        # Advantage blessings
        advantage_blessings = [
            Option(
                name=LocalStr("blessing.choose_rare_colorless_card_option"),
                actions=[ChooseAddRandomCardAction(pile="deck", total=3, namespace="colorless", rarity=RarityType.RARE, selection_kind="neow")]
            ),
            Option(
                name=LocalStr("blessing.remove_two_cards_option"),
                actions=[ChooseRemoveCardAction(pile="deck", amount=2)]
            ),
            Option(
                name=LocalStr("blessing.random_rare_relic_option"),
                actions=[AddRandomRelicAction(rarities=[RarityType.RARE])]
            ),
            Option(
                name=LocalStr("blessing.choose_rare_card_option"),
                actions=[ChooseAddRandomCardAction(pile="deck", total=3, namespace=game_state.player.namespace, rarity=RarityType.RARE, selection_kind="neow")]
            ),
            Option(
                name=LocalStr("blessing.gain_250_gold_option"),
                actions=[AddGoldAction(amount=250)]
            ),
            Option(
                name=LocalStr("blessing.transform_two_cards_option"),
                actions=[ChooseTransformCardAction(pile="deck", amount=2)]
            ),
            Option(
                name=LocalStr("blessing.big_max_hp_option", amount=max_hp_large_increase),
                actions=[ModifyMaxHpAction(amount=max_hp_large_increase)]
            ),
        ]
        
        
        card_blessing = rng.choice(card_blessings)
        non_card_blessing = rng.choice(non_card_blessings)
        disadvantage_blessing = rng.choice(disadvantage_blessings)
        drawback_key = getattr(disadvantage_blessing.name, "key", "")
        excluded_benefit = {
            "blessing.lose_max_hp_option": "blessing.big_max_hp_option",
            "blessing.lose_all_gold_option": "blessing.gain_250_gold_option",
            "blessing.obtain_curse_option": "blessing.remove_two_cards_option",
        }.get(drawback_key)
        advantage_blessing = rng.choice([
            option for option in advantage_blessings
            if getattr(option.name, "key", "") != excluded_benefit
        ])
        # The single exchange candidate advances the stream during menu generation.
        rng.randint(0, 0)

        mixed_actions: list[Action]
        if drawback_key == "blessing.obtain_curse_option":
            benefit, = advantage_blessing.actions
            mixed_actions = [LambdaAction(self._activate_cursed_blessing, args=[benefit])]
        else:
            mixed_actions = disadvantage_blessing.actions + advantage_blessing.actions
        mixed_blessing = Option(
            name=disadvantage_blessing.name + advantage_blessing.name,
            actions=mixed_actions
        )
        
        # Relic blessing
        if game_state.player.relics:
            relic_blessing = Option(
                name=LocalStr("blessing.replace_starter_relic_option"),
                actions=[
                    LoseRelicAction(relic=game_state.player.relics[0]),
                    AddRandomRelicAction(rarities=[RarityType.BOSS])
                ]
            )
            options = [card_blessing, non_card_blessing, mixed_blessing, relic_blessing]
        else:
            options = [card_blessing, non_card_blessing, mixed_blessing]
        
        game_state.action_queue.add_action(
            InputRequestAction(
                title=LocalStr("ui.choose_blessings"),
                options=options
            )
        )
