from datetime import datetime as dt
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions


class TruckBase(BaseModel):
    """
    Shared fields for truck objects.
    """

    truck_number: str = Field(
        max_length=32,
        title="Truck Number",
        description="Fleet number painted on the truck. Unique.",
    )

    license_plate: Optional[str] = Field(
        default=None,
        max_length=16,
        title="License Plate",
        description="Registration plate. Unique when set.",
    )

    make: Optional[str] = Field(
        default=None,
        max_length=64,
        title="Make",
        description="Manufacturer.",
    )

    model: Optional[str] = Field(
        default=None,
        max_length=64,
        title="Model",
        description="Model name.",
    )

    model_year: Optional[int] = Field(
        default=None,
        ge=1980,
        le=2100,
        title="Model Year",
        description="Model year.",
    )

    capacity_gallons: Decimal = Field(
        gt=0,
        max_digits=8,
        decimal_places=2,
        title="Capacity (gallons)",
        description="Maximum gallons the truck can carry.",
    )

    enabled: bool = Field(
        default=True,
        title="Enabled",
        description="Whether the truck is in service and can be assigned.",
    )

    notes: Optional[str] = Field(
        default=None,
        title="Notes",
        description="Free-form notes.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class TruckCreate(TruckBase):
    """
    API payload for creating a truck.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class TruckUpdate(BaseModel):
    """
    API payload for partially updating a truck.
    """

    truck_number: Optional[str] = Field(
        default=None,
        max_length=32,
        title="Truck Number",
        description="Updated fleet number.",
    )

    license_plate: Optional[str] = Field(
        default=None,
        max_length=16,
        title="License Plate",
        description="Updated registration plate.",
    )

    make: Optional[str] = Field(
        default=None,
        max_length=64,
        title="Make",
        description="Updated manufacturer.",
    )

    model: Optional[str] = Field(
        default=None,
        max_length=64,
        title="Model",
        description="Updated model name.",
    )

    model_year: Optional[int] = Field(
        default=None,
        ge=1980,
        le=2100,
        title="Model Year",
        description="Updated model year.",
    )

    capacity_gallons: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=8,
        decimal_places=2,
        title="Capacity (gallons)",
        description="Updated capacity.",
    )

    enabled: Optional[bool] = Field(
        default=None,
        title="Enabled",
        description="Put the truck in or out of service.",
    )

    notes: Optional[str] = Field(
        default=None,
        title="Notes",
        description="Updated notes.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class Truck(TruckBase):
    """
    Full truck representation returned by the API.
    """

    pid: UUID = Field(
        title="PID",
        description="Unique identifier for this truck object.",
    )

    created_at: Optional[dt] = Field(
        default=None,
        title="Created At",
        description="Timestamp when the truck record was created.",
    )

    updated_at: Optional[dt] = Field(
        default=None,
        title="Updated At",
        description="Timestamp when the truck record was last updated.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class TruckSearchOptions(SearchOptions):
    """
    Search and filtering options for querying trucks.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
