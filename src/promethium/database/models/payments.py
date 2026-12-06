from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text, Uuid
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..engine import PromethiumBase
from .mixins import HasPid, HasTimestamps
from ... import schemas as s


class Payments(HasPid, HasTimestamps, PromethiumBase):
    """Payments applied against invoices."""

    # Foreign Keys
    invoice_pid: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("invoices.pid", ondelete="CASCADE"),
        nullable=False,
        info={"searchable": True},
    )
    recorded_by_pid: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("users.pid", ondelete="SET NULL"),
        nullable=True,
        info={"searchable": True},
    )

    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, info={"searchable": True})
    method: Mapped[s.PaymentMethods] = mapped_column(
        SAEnum(s.PaymentMethods),
        nullable=False,
        info={"searchable": True},
    )
    paid_on: Mapped[date] = mapped_column(Date, nullable=False, default=date.today, info={"searchable": True})
    reference: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})
    notes: Mapped[str | None] = mapped_column(Text, nullable=True, info={"searchable": True})

    # -------------------------
    # Relationships
    # -------------------------

    invoice: Mapped["Invoices"] = relationship(
        "Invoices",
        back_populates="payments",
        lazy="selectin",
        uselist=False,
    )
    recorded_by: Mapped["Users | None"] = relationship(
        "Users",
        foreign_keys=lambda: [Payments.recorded_by_pid],
        lazy="selectin",
        uselist=False,
    )

    __table_args__ = (
        Index("ix_payments__invoice_pid", "invoice_pid"),
        Index("ix_payments__paid_on", "paid_on"),
        CheckConstraint("amount > 0", name="payment_amount_positive_chk_1"),
        {
            "info": {
                "searchable": True,
                "default_search": ["reference", "notes"],
                "default_sort": "paid_on",
                "default_sort_desc": True,
            }
        },
    )
