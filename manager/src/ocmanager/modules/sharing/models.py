"""Shared cards (DESFire DAM): several independent organisations on one card.

New tables only (no change to existing ones), so existing databases keep working.
"""

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ...core.db import Base, Timestamped

CARD_MODES = ("open", "dam_owner", "dam_guest")


class CardOwner(Timestamped, Base):
    """This organisation hands out the cards: it holds the DAM keys and grants slots."""
    __tablename__ = "card_owner"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), unique=True)
    dev_keys: Mapped[bool] = mapped_column(Boolean, default=False)
    next_slot: Mapped[int] = mapped_column(Integer, default=1)


class OwnerSecret(Base):
    __tablename__ = "owner_secret"
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(32))
    blob: Mapped[bytes] = mapped_column(LargeBinary)


class DamGrant(Timestamped, Base):
    """A slot the owner granted — to one of its own sites or to a partner organisation."""
    __tablename__ = "dam_grant"
    __table_args__ = (UniqueConstraint("tenant_id", "slot"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(200))
    aid: Mapped[str] = mapped_column(String(6))
    slot: Mapped[int] = mapped_column(Integer)
    quota_blocks: Mapped[int] = mapped_column(Integer)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("site.id", ondelete="SET NULL"))   # own site
    created_by: Mapped[str] = mapped_column(String(64), default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)       # part1, enck, dammac (no keys)


class SiteCards(Timestamped, Base):
    """How one site gets onto cards: open (create app directly) or DAM (owner / guest)."""
    __tablename__ = "site_cards"
    site_id: Mapped[int] = mapped_column(ForeignKey("site.id", ondelete="CASCADE"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16), default="open")
    slot: Mapped[int | None] = mapped_column(Integer)
    quota_blocks: Mapped[int | None] = mapped_column(Integer)
    owner_label: Mapped[str] = mapped_column(String(200), default="")   # who granted the slot (guest)
