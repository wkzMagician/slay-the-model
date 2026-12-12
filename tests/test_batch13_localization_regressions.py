import localization
import pytest

from enemies.act1.cultist import Cultist
from engine.game_state import game_state
from potions.global_potions import (
    DexterityPotion, FairyInABottle, FearPotion, FlexPotion, FruitJuice,
    RegenPotion, SpeedPotion, StrengthPotion,
)
from relics.global_relics.boss import SacredBark


@pytest.mark.parametrize("language", ["en", "zh"])
@pytest.mark.parametrize("bark", [False, True])
@pytest.mark.parametrize("factory,base,power", [
    (StrengthPotion, 2, "Strength"), (DexterityPotion, 2, "Dexterity"),
    (FearPotion, 3, "Vulnerable"), (FlexPotion, 5, "Strength"),
    (SpeedPotion, 5, "Dexterity"), (RegenPotion, 5, "Regeneration"),
    (FairyInABottle, 30, None), (FruitJuice, 5, None),
])
def test_potion_description_matches_applied_potency(monkeypatch, language, bark, factory, base, power):
    monkeypatch.setattr(localization, "current_language", language)
    player = game_state.player
    player.relics = [SacredBark()] if bark else []
    player.max_hp = 100
    player.hp = 0 if factory is FairyInABottle else 100
    target = Cultist() if factory is FearPotion else player
    potion = factory()
    expected = base * (2 if bark else 1)
    description = potion.info().splitlines()[-1]
    assert "{" not in description and str(expected) in description
    if factory is FairyInABottle:
        assert f"{expected}%" in description
    potion.on_use([target])
    game_state.drive_actions()
    if power:
        applied = target.get_power(power)
        assert applied is not None and applied.amount == expected
    elif factory is FruitJuice:
        assert player.max_hp == 100 + expected
    else:
        assert player.hp == expected


def test_batch13_missing_ui_and_blessing_keys_exist_in_both_languages():
    required_keys = [
        "ui.choose_relic",
        "ui.skip_relic",
        "ui.choose_boss_relic",
        "ui.done",
        "blessing.remove_card_option",
        "blessing.transform_card_option",
        "blessing.replace_starter_relic_option",
        "stance.calm",
        "stance.wrath",
        "stance.choose_stance",
    ]

    for language in ("en", "zh"):
        for key in required_keys:
            assert key in localization.translations[language]


def test_ambrosia_and_duplication_potion_text_matches_current_behavior():
    assert localization.translations["en"]["potions.Ambrosia.description"] == "Enter Divinity."
    assert localization.translations["en"]["potions.DuplicationPotion.description"] == (
        "This turn, your next card is played twice."
    )
    assert localization.translations["zh"]["potions.Ambrosia.description"] == "进入神格。"
    assert localization.translations["zh"]["potions.DuplicationPotion.description"] == (
        "本回合中，你打出的下一张牌会额外触发一次。"
    )


def test_shop_removed_card_message_is_localized_in_chinese():
    original_language = localization.current_language
    try:
        localization.set_language("zh")
        assert localization.t("ui.shop_removed_card", card="打击", price=75) == (
            "已从牌组中移除 打击，花费 75 金币"
        )
    finally:
        localization.set_language(original_language)


def test_potion_belt_shop_description_exists_in_both_languages():
    assert (
        localization.translations["en"]["relics.PotionBeltShop.description"]
        == "Gain 2 additional potion slots."
    )
    assert (
        localization.translations["zh"]["relics.PotionBeltShop.description"]
        == "获得 2 个额外药水栏位。"
    )
