from datetime import date, datetime as dt
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions


class PaymentMethods(str, Enum):
    """
    How a payment was made.
    """

    CASH = "CASH"
    CHECK = "CHECK"
    CREDIT_CARD = "CREDIT_CARD"
    ACH = "ACH"


class PaymentBase(BaseModel):
    """
    Shared fields for payment objects.
    """

    invoice_pid: UUID = Field(
        title="Invoice PID",
        description="Identifier of the invoice this payment applies to.",
    )

    amount: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
        title="Amount",
        description="Amount paid.",
    )

    method: PaymentMethods = Field(
        title="Method",
        description="Payment method.",
    )

    paid_on: Optional[date] = Field(
        default=None,
        title="Paid On",
        description="Date the payment was received. Defaults to today.",
    )

    reference: Optional[str] = Field(
        default=None,
        max_length=64,
        title="Reference",
        description="Check number, card authorization or transaction reference.",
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


class PaymentCreate(PaymentBase):
    """
    API payload for recording a payment.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class PaymentDBCreate(PaymentBase):
    """
    Internal schema for database insertion of a payment. The manager layer resolves
    the payment date and records who entered it.
    """

    paid_on: date = Field(
        title="Paid On",
        description="Date the payment was received.",
    )

    recorded_by_pid: Optional[UUID] = Field(
        default=None,
        title="Recorded By PID",
        description="Identifier of the user recording the payment.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class PaymentUpdate(BaseModel):
    """
    API payload for partially updating a payment.
    """

    amount: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2,
        title="Amount",
        description="Updated amount.",
    )

    method: Optional[PaymentMethods] = Field(
        default=None,
        title="Method",
        description="Updated payment method.",
    )

    paid_on: Optional[date] = Field(
        default=None,
        title="Paid On",
        description="Updated payment date.",
    )

    reference: Optional[str] = Field(
        default=None,
        max_length=64,
        title="Reference",
        description="Updated reference.",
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


class Payment(PaymentBase):
    """
    Full payment representation returned by the API.
    """

    pid: UUID = Field(
        title="PID",
        description="Unique identifier for this payment object.",
    )

    recorded_by_pid: Optional[UUID] = Field(
        default=None,
        title="Recorded By PID",
        description="Identifier of the user who recorded the payment.",
    )

    created_at: Optional[dt] = Field(
        default=None,
        title="Created At",
        description="Timestamp when the payment record was created.",
    )

    updated_at: Optional[dt] = Field(
        default=None,
        title="Updated At",
        description="Timestamp when the payment record was last updated.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class PaymentSearchOptions(SearchOptions):
    """
    Search and filtering options for querying payments.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
