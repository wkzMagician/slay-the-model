import pytest

from actions.combat import AttackAction, DealDamageAction
from cards.colorless.wound import Wound
from cards.defect.claw import Claw
from enemies.act1.cultist import Cultist
from enemies.act2.book_of_stabbing import BookOfStabbing
from powers.definitions.buffer import BufferPower
from tests.test_combat_utils import create_test_helper
from utils.types import DamageType


@pytest.mark.parametrize("block,buffer,expected_loss,expected_wounds", [
    (0, False, 14, 2),
    (7, False, 7, 1),
    (14, False, 0, 0),
    (0, True, 7, 1),
])
def test_painful_stabs_after_each_unblocked_hit(block, buffer, expected_loss, expected_wounds):
    helper = create_test_helper()
    player = helper.create_player()
    helper.game_state.ascension = 20
    book = BookOfStabbing()
    helper.start_combat([book])
    player.block = block
    if buffer:
        player.add_power(BufferPower(amount=1))

    book.intentions["Multi Stab"].execute()
    helper.game_state.drive_actions()

    assert player.hp == 80 - expected_loss
    discard = player.card_manager.get_pile("discard_pile")
    assert sum(isinstance(card, Wound) for card in discard) == expected_wounds


def test_painful_stabs_ignores_player_attacks_other_sources_and_thorns():
    helper = create_test_helper()
    player = helper.create_player()
    book = BookOfStabbing()
    cultist = Cultist()
    helper.start_combat([book, cultist])
    claw = Claw()
    helper.add_card_to_hand(claw)
    before = book.hp

    assert helper.play_card(claw, target=book)
    assert book.hp == before - 3
    helper.game_state.add_actions([
        AttackAction(4, player, cultist, "attack"),
        DealDamageAction(3, player, source=book, damage_type=DamageType.THORNS),
    ])
    helper.game_state.drive_actions()

    assert player.hp == 73
    assert not any(isinstance(card, Wound) for card in player.card_manager.get_pile("discard_pile"))
