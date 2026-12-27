"""What the elf is allowed to learn from a receipt."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Motif = Literal["mug", "sock", "candle", "gadget", "toy", "book", "jewel", "kitchen", "present"]


class ReceiptFacts(BaseModel):
    is_receipt: bool = Field(description="False if this isn't a receipt, invoice or gift receipt.")
    item: str = Field(description="The main item, in a few plain words.")
    merchant: str | None = Field(description="Shop name as printed.")
    order_number: str | None = Field(description="Order or receipt number as printed.")
    price: str | None = Field(description="Item price with its currency, as printed.")
    purchased_on: date | None
    delivered_on: date | None
    return_by: date | None = Field(
        description="A last return date printed for this purchase. Never calculate one."
    )
    return_window_days: int | None = Field(description="Days allowed for returns, if printed.")
    window_starts: Literal["purchase", "delivery", "unstated"]
    holiday_return_by: date | None = Field(
        description="Extended last return date printed in a holiday returns policy."
    )
    holiday_from: date | None = Field(description="First purchase date the extension covers.")
    holiday_to: date | None = Field(description="Last purchase date the extension covers.")
    warranty_months: int | None
    policy_quote: str | None = Field(
        description="The return policy sentence, copied word for word from the receipt."
    )
    given_by: str | None = Field(
        default=None, description="Who gave this present, if the receipt or a gift tag says."
    )
    motif: Motif = Field(description="The picture that best matches the item.")


def _squash(text: str) -> str:
    return re.sub(r"\W+", " ", text).strip().lower()


def quote_is_real(quote: str | None, source_text: str) -> bool:
    """Check that the quoted policy really appears in a text receipt."""
    return bool(quote) and _squash(quote) != "" and _squash(quote) in _squash(source_text)
