from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..engine import PromethiumBase
from .mixins import HasEnabled, HasPid, HasTimestamps


class Tanks(HasPid, HasEnabled, HasTimestamps, PromethiumBase):
    """Oil tanks. A customer may have several, each at its own delivery address."""

    # Foreign Keys
    customer_pid: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("customers.pid", ondelete="CASCADE"),
        nullable=False,
        info={"searchable": True},
    )

    label: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    description: Mapped[str | None] = mapped_column(Text, nullable=True, info={"searchable": True})

    # Delivery address for this tank.
    street_address: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    town: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    state: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    postal_code: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    delivery_instructions: Mapped[str | None] = mapped_column(Text, nullable=True, info={"searchable": True})

    # Size and consumption, used for refill projections.
    capacity_gallons: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=Decimal("275.00"), info={"searchable": True})
    estimated_daily_usage_gallons: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True, info={"searchable": True})
    last_delivery_on: Mapped[date | None] = mapped_column(Date, nullable=True, info={"searchable": True})

    # -------------------------
    # Relationships
    # -------------------------

    customer: Mapped["Customers"] = relationship(
        "Customers",
        back_populates="tanks",
        lazy="selectin",
        uselist=False,
    )
    orders: Mapped[list["DeliveryOrders"]] = relationship(
        "DeliveryOrders",
        back_populates="tank",
        passive_deletes="all",
        lazy="raise",
    )

    __table_args__ = (
        Index("ix_tanks__customer_pid", "customer_pid"),
        Index("ix_tanks__town", "town"),
        Index("ix_tanks__last_delivery_on", "last_delivery_on"),
        UniqueConstraint("customer_pid", "label", name="tank_customer_label_unq_1"),
        CheckConstraint("capacity_gallons > 0", name="tank_capacity_positive_chk_1"),
        {
            "info": {
                "searchable": True,
                "default_search": ["label", "description", "street_address", "town", "postal_code"],
                "default_sort": "label",
            }
        },
    )
