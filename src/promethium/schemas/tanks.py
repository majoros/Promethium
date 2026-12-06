from datetime import date, datetime as dt
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions


class TankBase(BaseModel):
    """
    Shared fields for tank objects.
    """

    label: str = Field(
        max_length=100,
        title="Label",
        description="Short name for the tank, unique per customer (e.g. 'Main house', 'Barn').",
    )

    description: Optional[str] = Field(
        default=None,
        title="Description",
        description="Where the tank is and anything the driver should know about it.",
    )

    street_address: str = Field(
        max_length=255,
        title="Street Address",
        description="Delivery street address for this tank.",
    )

    town: str = Field(
        max_length=100,
        title="Town",
        description="Delivery town or city.",
    )

    state: str = Field(
        min_length=2,
        max_length=2,
        title="State",
        description="Two-letter state code.",
    )

    postal_code: str = Field(
        max_length=10,
        title="Postal Code",
        description="ZIP or ZIP+4 code.",
    )

    delivery_instructions: Optional[str] = Field(
        default=None,
        title="Delivery Instructions",
        description="Access notes for the driver (gate codes, dogs, fill pipe location).",
    )

    capacity_gallons: Decimal = Field(
        default=Decimal("275.00"),
        gt=0,
        max_digits=8,
        decimal_places=2,
        title="Capacity (gallons)",
        description="Tank size in gallons.",
    )

    estimated_daily_usage_gallons: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=6,
        decimal_places=2,
        title="Estimated Daily Usage (gallons)",
        description="Average gallons burned per day, used to project the next refill.",
    )

    last_delivery_on: Optional[date] = Field(
        default=None,
        title="Last Delivery On",
        description="Date of the most recent delivery to this tank.",
    )

    enabled: bool = Field(
        default=True,
        title="Enabled",
        description="Whether the tank is active and should receive deliveries.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class TankCreate(TankBase):
    """
    API payload for creating a tank.
    """

    customer_pid: UUID = Field(
        title="Customer PID",
        description="Identifier of the customer that owns the tank.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class TankUpdate(BaseModel):
    """
    API payload for partially updating a tank. A tank cannot be moved to another customer.
    """

    label: Optional[str] = Field(
        default=None,
        max_length=100,
        title="Label",
        description="Updated label.",
    )

    description: Optional[str] = Field(
        default=None,
        title="Description",
        description="Updated description.",
    )

    street_address: Optional[str] = Field(
        default=None,
        max_length=255,
        title="Street Address",
        description="Updated delivery street address.",
    )

    town: Optional[str] = Field(
        default=None,
        max_length=100,
        title="Town",
        description="Updated delivery town.",
    )

    state: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=2,
        title="State",
        description="Updated two-letter state code.",
    )

    postal_code: Optional[str] = Field(
        default=None,
        max_length=10,
        title="Postal Code",
        description="Updated ZIP code.",
    )

    delivery_instructions: Optional[str] = Field(
        default=None,
        title="Delivery Instructions",
        description="Updated access notes.",
    )

    capacity_gallons: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=8,
        decimal_places=2,
        title="Capacity (gallons)",
        description="Updated tank size.",
    )

    estimated_daily_usage_gallons: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=6,
        decimal_places=2,
        title="Estimated Daily Usage (gallons)",
        description="Updated daily usage estimate.",
    )

    last_delivery_on: Optional[date] = Field(
        default=None,
        title="Last Delivery On",
        description="Updated last delivery date.",
    )

    enabled: Optional[bool] = Field(
        default=None,
        title="Enabled",
        description="Enable/disable the tank.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class Tank(TankBase):
    """
    Full tank representation returned by the API.
    """

    pid: UUID = Field(
        title="PID",
        description="Unique identifier for this tank object.",
    )

    customer_pid: UUID = Field(
        title="Customer PID",
        description="Identifier of the customer that owns the tank.",
    )

    created_at: Optional[dt] = Field(
        default=None,
        title="Created At",
        description="Timestamp when the tank record was created.",
    )

    updated_at: Optional[dt] = Field(
        default=None,
        title="Updated At",
        description="Timestamp when the tank record was last updated.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class TankSearchOptions(SearchOptions):
    """
    Search and filtering options for querying tanks.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
