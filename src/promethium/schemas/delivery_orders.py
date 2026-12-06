from datetime import date, datetime as dt
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions
from .customers import Customer
from .tanks import Tank
from .trucks import Truck
from .users import User


class OrderTypes(str, Enum):
    """
    How a delivery order was originated.
    """

    AUTOMATIC = "AUTOMATIC"
    WILL_CALL = "WILL_CALL"
    EMERGENCY = "EMERGENCY"


class OrderStatuses(str, Enum):
    """
    Lifecycle of a delivery order.
    """

    PENDING = "PENDING"
    SCHEDULED = "SCHEDULED"
    DISPATCHED = "DISPATCHED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class DeliveryOrderBase(BaseModel):
    """
    Shared fields for delivery order objects.
    """

    order_type: OrderTypes = Field(
        default=OrderTypes.WILL_CALL,
        title="Order Type",
        description="Automatic (office scheduled), will-call (customer requested) or emergency.",
    )

    customer_pid: UUID = Field(
        title="Customer PID",
        description="Identifier of the customer being billed.",
    )

    tank_pid: UUID = Field(
        title="Tank PID",
        description="Identifier of the tank receiving the delivery. Must belong to the customer.",
    )

    driver_pid: Optional[UUID] = Field(
        default=None,
        title="Driver PID",
        description="Identifier of the assigned driver, if any.",
    )

    truck_pid: Optional[UUID] = Field(
        default=None,
        title="Truck PID",
        description="Identifier of the assigned truck, if any.",
    )

    requested_gallons: Decimal = Field(
        gt=0,
        max_digits=8,
        decimal_places=2,
        title="Requested Gallons",
        description="Gallons requested or projected for this delivery.",
    )

    price_per_gallon: Decimal = Field(
        ge=0,
        max_digits=6,
        decimal_places=3,
        title="Price Per Gallon",
        description="Posted price per gallon at the time the order was placed.",
    )

    scheduled_on: Optional[date] = Field(
        default=None,
        title="Scheduled On",
        description="Planned delivery date.",
    )

    delivery_notes: Optional[str] = Field(
        default=None,
        title="Delivery Notes",
        description="Notes for or from the driver.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrderCreate(DeliveryOrderBase):
    """
    API payload for creating a delivery order.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrderDBCreate(DeliveryOrderBase):
    """
    Internal schema for database insertion of a delivery order. The manager layer
    assigns the order number and creator.
    """

    order_number: str = Field(
        max_length=32,
        title="Order Number",
        description="Human-readable order number. Unique.",
    )

    status: OrderStatuses = Field(
        default=OrderStatuses.PENDING,
        title="Status",
        description="Initial lifecycle status.",
    )

    created_by_pid: Optional[UUID] = Field(
        default=None,
        title="Created By PID",
        description="Identifier of the user creating the order.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrderUpdate(BaseModel):
    """
    API payload for partially updating a delivery order.
    """

    order_type: Optional[OrderTypes] = Field(
        default=None,
        title="Order Type",
        description="Updated order type.",
    )

    status: Optional[OrderStatuses] = Field(
        default=None,
        title="Status",
        description="Updated status.",
    )

    tank_pid: Optional[UUID] = Field(
        default=None,
        title="Tank PID",
        description="Updated tank. Must belong to the order's customer.",
    )

    driver_pid: Optional[UUID] = Field(
        default=None,
        title="Driver PID",
        description="Updated assigned driver.",
    )

    truck_pid: Optional[UUID] = Field(
        default=None,
        title="Truck PID",
        description="Updated assigned truck.",
    )

    requested_gallons: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=8,
        decimal_places=2,
        title="Requested Gallons",
        description="Updated requested gallons.",
    )

    delivered_gallons: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=8,
        decimal_places=2,
        title="Delivered Gallons",
        description="Gallons actually delivered.",
    )

    price_per_gallon: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=6,
        decimal_places=3,
        title="Price Per Gallon",
        description="Updated price per gallon.",
    )

    scheduled_on: Optional[date] = Field(
        default=None,
        title="Scheduled On",
        description="Updated planned delivery date.",
    )

    delivered_at: Optional[dt] = Field(
        default=None,
        title="Delivered At",
        description="Timestamp the delivery was completed.",
    )

    delivery_notes: Optional[str] = Field(
        default=None,
        title="Delivery Notes",
        description="Updated delivery notes.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrder(DeliveryOrderBase):
    """
    Full delivery order representation returned by the API.
    """

    pid: UUID = Field(
        title="PID",
        description="Unique identifier for this order object.",
    )

    order_number: str = Field(
        title="Order Number",
        description="Human-readable order number. Unique.",
    )

    status: OrderStatuses = Field(
        title="Status",
        description="Current lifecycle status.",
    )

    created_by_pid: Optional[UUID] = Field(
        default=None,
        title="Created By PID",
        description="Identifier of the user who created the order.",
    )

    delivered_gallons: Optional[Decimal] = Field(
        default=None,
        title="Delivered Gallons",
        description="Gallons actually delivered, once completed.",
    )

    delivered_at: Optional[dt] = Field(
        default=None,
        title="Delivered At",
        description="Timestamp the delivery was completed.",
    )

    customer: Optional[Customer] = Field(
        default=None,
        title="Customer",
        description="Resolved customer (if included).",
    )

    tank: Optional[Tank] = Field(
        default=None,
        title="Tank",
        description="Resolved tank (if included).",
    )

    driver: Optional[User] = Field(
        default=None,
        title="Driver",
        description="Resolved driver (if included).",
    )

    truck: Optional[Truck] = Field(
        default=None,
        title="Truck",
        description="Resolved truck (if included).",
    )

    created_at: Optional[dt] = Field(
        default=None,
        title="Created At",
        description="Timestamp when the order record was created.",
    )

    updated_at: Optional[dt] = Field(
        default=None,
        title="Updated At",
        description="Timestamp when the order record was last updated.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrderSchedule(BaseModel):
    """
    API payload for assigning a day, driver and truck to an order.
    """

    scheduled_on: date = Field(
        title="Scheduled On",
        description="Planned delivery date.",
    )

    driver_pid: UUID = Field(
        title="Driver PID",
        description="Identifier of the driver to assign.",
    )

    truck_pid: UUID = Field(
        title="Truck PID",
        description="Identifier of the truck to assign.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrderComplete(BaseModel):
    """
    API payload for recording what was delivered.
    """

    delivered_gallons: Decimal = Field(
        gt=0,
        max_digits=8,
        decimal_places=2,
        title="Delivered Gallons",
        description="Gallons actually delivered.",
    )

    delivered_at: Optional[dt] = Field(
        default=None,
        title="Delivered At",
        description="Timestamp the delivery was completed. Defaults to now.",
    )

    delivery_notes: Optional[str] = Field(
        default=None,
        title="Delivery Notes",
        description="Notes from the driver.",
    )

    create_invoice: bool = Field(
        default=True,
        title="Create Invoice",
        description="Raise the invoice from the delivered gallons.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrderCancel(BaseModel):
    """
    API payload for cancelling an order.
    """

    reason: Optional[str] = Field(
        default=None,
        title="Reason",
        description="Why the order was cancelled.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryOrderSearchOptions(SearchOptions):
    """
    Search and filtering options for querying delivery orders.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
