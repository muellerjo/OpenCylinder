"""Shared cards: the organisation's preselection for new cards (suggest a PIN or not).

New table only (no change to existing ones), so existing databases keep working.
Tables of an earlier DAM-based version (card_owner, owner_secret, dam_grant,
partner_grant) may still exist in older databases; they are no longer used.
"""

from sqlalchemy import Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from ...core.db import Base


class CardPolicy(Base):
    """Preselect "protect this card with a PIN" in the card station (the holder decides)."""
    __tablename__ = "card_policy"
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), primary_key=True)
    lock_cards: Mapped[bool] = mapped_column(Boolean, default=True)      # name from an earlier version: = suggest PIN
