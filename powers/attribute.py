"""Shared rules for Strength, Dexterity and Focus."""

from powers.base import Power


class SignedAttributePower(Power):
    def __init__(self, amount: int = 0, duration: int = -1, owner=None):
        super().__init__(amount=amount, duration=duration, owner=owner)
        self.amount = amount

    @Power.amount.setter
    def amount(self, value: int):
        self._amount = int(value)
        self.is_buff = self._amount >= 0

    def stack_amount(self, amount: int) -> None:
        self.amount = max(-999, min(999, self.amount + amount))
        if self.amount == 0 and self.owner is not None:
            self.owner.remove_power(self)
