"""Payment provider seam. MockProvider approves everything so the UI flow works end to end.

To go live: implement a StripeProvider (PaymentIntents + the Stripe mobile payment sheet) and
confirm the intent server-side via webhook before marking an Order as paid."""
from dataclasses import dataclass
from typing import Protocol


@dataclass
class PaymentResult:
    ok: bool
    method_label: str
    reference: str


class PaymentProvider(Protocol):
    def charge(self, *, user_id: int, amount_cents: int, description: str) -> PaymentResult: ...


class MockProvider:
    def charge(self, *, user_id: int, amount_cents: int, description: str) -> PaymentResult:
        if amount_cents == 0:
            return PaymentResult(True, "Free", "free")
        reference = f"mock_{user_id}_{amount_cents}"
        return PaymentResult(True, "Visa •••• 4242", reference)


provider: PaymentProvider = MockProvider()
