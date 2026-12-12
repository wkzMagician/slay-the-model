"""Pay the masked bandits or fight for their gold and relic."""
from actions.base import LambdaAction
from actions.combat import StartFightAction
from actions.display import DisplayTextAction, InputRequestAction
from actions.reward import AddGoldAction, AddRelicAction, LoseGoldAction
from enemies.act2.masked_bandits import Bear, Pointy, Romeo
from engine.game_state import game_state
from engine.random_streams import get_rng
from engine.runtime_api import add_action, add_actions
from events.base_event import Event, relic_or_circlet
from events.event_pool import register_event
from localization import LocalStr
from relics.global_relics.event import RedMask
from utils.option import Option


@register_event(category="event", event_id="masked_bandits", acts=[2], weight=100)
class MaskedBandits(Event):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.choice_made = False
        self.bandits = []

    def trigger(self) -> None:
        if self.bandits or self.event_ended:
            return
        self.bandits = [Pointy(), Romeo(), Bear()]
        relic = relic_or_circlet(RedMask())
        options = [
            Option(LocalStr("events.masked_bandits.pay"), [LambdaAction(self._pay)],
                   detail=LocalStr("events.masked_bandits.pay_detail", gold=game_state.player.gold)),
            Option(LocalStr("events.masked_bandits.fight"), [LambdaAction(self._fight, args=[relic])],
                   detail=LocalStr("events.masked_bandits.fight_detail", relic=relic.local("name"))),
        ]
        add_actions([
            DisplayTextAction(text_key="events.masked_bandits.description"),
            InputRequestAction(title=LocalStr("events.masked_bandits.title"), options=options),
        ])

    def _pay(self) -> None:
        if self.choice_made:
            return
        self.choice_made = True
        LoseGoldAction(amount=game_state.player.gold).execute()
        self.end_event()

    def _fight(self, relic) -> None:
        if self.choice_made:
            return
        self.choice_made = True
        bounds = (0, 30) if game_state.config.daily_run else (25, 35)
        gold = AddGoldAction(get_rng("misc").randint(*bounds), source="event_combat")
        add_action(StartFightAction(
            enemies=self.bandits,
            pre_potion_reward_count=2,
            victory_rewards=[gold, AddRelicAction(relic)],
            finish_rewards=LambdaAction(self.end_event),
            escape_actions=[LambdaAction(self.end_event)],
        ), to_front=True)
