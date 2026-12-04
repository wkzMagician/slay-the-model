import re

import pytest

from enemies.act1.spike_slime import SpikeSlimeL
from enemies.act1.the_guardian import TheGuardian
from enemies.act2.book_of_stabbing import BookOfStabbing
from enemies.act2.mugger import Mugger
from enemies.act2.mystic import Mystic
from enemies.act2.shelled_parasite import ShelledParasite
from enemies.act2.spheric_guardian import SphericGuardian
from enemies.act2.the_champ import TheChamp
from enemies.act3.nemesis import Nemesis
from enemies.act3.repulsor import Repulsor
from enemies.act3.spiker import Spiker
from enemies.act4.spire_shield import SpireShield
from localization import set_language
from tests.test_combat_utils import create_test_helper


def test_nemesis_tri_burn_description_localizes_without_raw_key():
    enemy = Nemesis()
    enemy.current_intention = enemy.intentions["Tri Burn"]

    desc = enemy.current_intention.description.resolve()

    assert desc
    assert not desc.startswith("enemies.")
    assert desc != "description"


@pytest.mark.parametrize("ascension", [0, 20])
def test_spiker_buff_adds_two_permanent_thorns_per_use(ascension):
    helper = create_test_helper()
    helper.create_player()
    helper.game_state.ascension = ascension
    enemy = Spiker()
    helper.start_combat([enemy])
    intent = enemy.intentions["Buff Thorns"]

    for language, expected in (("en", "Gain 2 Thorns."), ("zh", "获得 2 层荆棘。")):
        set_language(language)
        assert intent.description.resolve() == expected

    existing_thorns = enemy.get_power("Thorns")
    initial = existing_thorns.amount if existing_thorns is not None else 0
    for uses in (1, 2):
        intent.execute()
        helper.game_state.drive_actions()
        thorns = enemy.get_power("Thorns")
        assert thorns is not None
        assert thorns.amount == initial + 2 * uses
        assert thorns.duration == -1


@pytest.mark.parametrize("factory,key,low,high", [
    (TheGuardian, "defensive_mode", 3, 4),
    (Mystic, "heal", 16, 20),
    (ShelledParasite, "life_suck", 10, 12),
    (SpireShield, "Bash", 12, 14),
    (BookOfStabbing, "Big Stab", 21, 24),
])
@pytest.mark.parametrize("ascension", [0, 20])
def test_previously_repaired_intentions_resolve_in_both_languages(factory, key, low, high, ascension):
    helper = create_test_helper()
    helper.create_player()
    helper.game_state.ascension = ascension
    intent = factory().intentions[key]
    for language in ("en", "zh"):
        set_language(language)
        description = intent.description.resolve()
        assert not re.search(r"\{[a-zA-Z0-9_.]+\}", description)
        assert str(high if ascension == 20 else low) in description


@pytest.mark.parametrize(
    "enemy_factory,intention_key",
    [
        (Mugger, "mug"),
        (SpikeSlimeL, "lick"),
        (SphericGuardian, "debuff_attack"),
        (Repulsor, "Attack"),
        (TheChamp, "Defensive Stance"),
        (TheChamp, "Gloat"),
        (TheChamp, "Anger"),
    ],
)
def test_intention_description_has_no_unresolved_placeholders(enemy_factory, intention_key):
    enemy = enemy_factory()
    if hasattr(enemy, "on_combat_start"):
        enemy.on_combat_start(floor=1)
    enemy.current_intention = enemy.intentions[intention_key]

    desc = enemy.current_intention.description.resolve()

    assert desc
    assert not re.search(r"\{[a-zA-Z0-9_.]+\}", desc), desc
