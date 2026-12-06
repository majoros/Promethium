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


class Invoices(HasPid, HasTimestamps, PromethiumBase):
    """Invoices, normally one per delivered order."""

    invoice_number: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})

    status: Mapped[s.InvoiceStatuses] = mapped_column(
        SAEnum(s.InvoiceStatuses),
        nullable=False,
        default=s.InvoiceStatuses.OPEN,
        info={"searchable": True},
    )

    # Foreign Keys
    customer_pid: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("customers.pid", ondelete="RESTRICT"),
        nullable=False,
        info={"searchable": True},
    )
    order_pid: Mapped[uuid.UUID | None] = mapped_column(
        Uuid,
        ForeignKey("delivery_orders.pid", ondelete="SET NULL"),
        nullable=True,
        info={"searchable": True},
    )

    issued_on: Mapped[date] = mapped_column(Date, nullable=False, default=date.today, info={"searchable": True})
    due_on: Mapped[date] = mapped_column(Date, nullable=False, info={"searchable": True})

    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, info={"searchable": True})
    tax: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"), info={"searchable": True})
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, info={"searchable": True})
    notes: Mapped[str | None] = mapped_column(Text, nullable=True, info={"searchable": True})

    # -------------------------
    # Relationships
    # -------------------------

    customer: Mapped["Customers"] = relationship(
        "Customers",
        back_populates="invoices",
        lazy="selectin",
        uselist=False,
    )
    order: Mapped["DeliveryOrders | None"] = relationship(
        "DeliveryOrders",
        back_populates="invoice",
        lazy="selectin",
        uselist=False,
    )
    payments: Mapped[list["Payments"]] = relationship(
        "Payments",
        back_populates="invoice",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    __table_args__ = (
        Index("ix_invoices__invoice_number", "invoice_number", unique=True),
        Index("ix_invoices__order_pid", "order_pid", unique=True),
        Index("ix_invoices__customer_pid", "customer_pid"),
        Index("ix_invoices__status", "status"),
        Index("ix_invoices__due_on", "due_on"),
        CheckConstraint("subtotal >= 0", name="invoice_subtotal_non_negative_chk_1"),
        CheckConstraint("tax >= 0", name="invoice_tax_non_negative_chk_1"),
        CheckConstraint("total >= 0", name="invoice_total_non_negative_chk_1"),
        {
            "info": {
                "searchable": True,
                "default_search": ["invoice_number", "notes"],
                "default_sort": "issued_on",
                "default_sort_desc": True,
            }
        },
    )
