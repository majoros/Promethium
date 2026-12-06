from __future__ import annotations

from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..engine import PromethiumBase
from .mixins import HasEnabled, HasPid, HasTimestamps


class Trucks(HasPid, HasEnabled, HasTimestamps, PromethiumBase):
    """Delivery trucks."""

    truck_number: Mapped[str] = mapped_column(String, nullable=False, info={"searchable": True})
    license_plate: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})
    make: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})
    model: Mapped[str | None] = mapped_column(String, nullable=True, info={"searchable": True})
    model_year: Mapped[int | None] = mapped_column(Integer, nullable=True, info={"searchable": True})
    capacity_gallons: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, info={"searchable": True})
    notes: Mapped[str | None] = mapped_column(Text, nullable=True, info={"searchable": True})

    # -------------------------
    # Relationships
    # -------------------------

    orders: Mapped[list["DeliveryOrders"]] = relationship(
        "DeliveryOrders",
        back_populates="truck",
        lazy="raise",
    )

    __table_args__ = (
        Index("ix_trucks__truck_number", "truck_number", unique=True),
        Index("ix_trucks__license_plate", "license_plate", unique=True),
        CheckConstraint("capacity_gallons > 0", name="truck_capacity_positive_chk_1"),
        {
            "info": {
                "searchable": True,
                "default_search": ["truck_number", "license_plate", "make", "model"],
                "default_sort": "truck_number",
            }
        },
    )
