from datetime import date, datetime as dt
from decimal import Decimal
from enum import Enum
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions
from .payments import Payment


class InvoiceStatuses(str, Enum):
    """
    Lifecycle of an invoice.
    """

    OPEN = "OPEN"
    PARTIAL = "PARTIAL"
    PAID = "PAID"
    VOID = "VOID"


class InvoiceBase(BaseModel):
    """
    Shared fields for invoice objects.
    """

    customer_pid: UUID = Field(
        title="Customer PID",
        description="Identifier of the customer being billed.",
    )

    order_pid: Optional[UUID] = Field(
        default=None,
        title="Order PID",
        description="Identifier of the delivery order being invoiced, if any.",
    )

    issued_on: Optional[date] = Field(
        default=None,
        title="Issued On",
        description="Invoice date. Defaults to today.",
    )

    due_on: Optional[date] = Field(
        default=None,
        title="Due On",
        description="Payment due date. Defaults to issued_on plus the customer's payment terms.",
    )

    subtotal: Decimal = Field(
        ge=0,
        max_digits=10,
        decimal_places=2,
        title="Subtotal",
        description="Amount before tax.",
    )

    tax: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        max_digits=10,
        decimal_places=2,
        title="Tax",
        description="Tax amount.",
    )

    notes: Optional[str] = Field(
        default=None,
        title="Notes",
        description="Free-form notes printed on the invoice.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class InvoiceCreate(InvoiceBase):
    """
    API payload for creating an invoice.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class InvoiceDBCreate(InvoiceBase):
    """
    Internal schema for database insertion of an invoice. The manager layer assigns
    the invoice number, resolves the dates and computes the total.
    """

    invoice_number: str = Field(
        max_length=32,
        title="Invoice Number",
        description="Human-readable invoice number. Unique.",
    )

    status: InvoiceStatuses = Field(
        default=InvoiceStatuses.OPEN,
        title="Status",
        description="Initial lifecycle status.",
    )

    issued_on: date = Field(
        title="Issued On",
        description="Invoice date.",
    )

    due_on: date = Field(
        title="Due On",
        description="Payment due date.",
    )

    total: Decimal = Field(
        ge=0,
        max_digits=10,
        decimal_places=2,
        title="Total",
        description="Subtotal plus tax.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class InvoiceUpdate(BaseModel):
    """
    API payload for partially updating an invoice.
    """

    status: Optional[InvoiceStatuses] = Field(
        default=None,
        title="Status",
        description="Updated status.",
    )

    due_on: Optional[date] = Field(
        default=None,
        title="Due On",
        description="Updated due date.",
    )

    subtotal: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
        title="Subtotal",
        description="Updated subtotal.",
    )

    tax: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
        title="Tax",
        description="Updated tax amount.",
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


class Invoice(InvoiceBase):
    """
    Full invoice representation returned by the API.
    """

    pid: UUID = Field(
        title="PID",
        description="Unique identifier for this invoice object.",
    )

    invoice_number: str = Field(
        title="Invoice Number",
        description="Human-readable invoice number. Unique.",
    )

    status: InvoiceStatuses = Field(
        title="Status",
        description="Current lifecycle status.",
    )

    total: Decimal = Field(
        title="Total",
        description="Subtotal plus tax.",
    )

    payments: List[Payment] = Field(
        default_factory=list,
        title="Payments",
        description="Payments applied to this invoice (if included).",
    )

    created_at: Optional[dt] = Field(
        default=None,
        title="Created At",
        description="Timestamp when the invoice record was created.",
    )

    updated_at: Optional[dt] = Field(
        default=None,
        title="Updated At",
        description="Timestamp when the invoice record was last updated.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class InvoiceVoid(BaseModel):
    """
    API payload for voiding an invoice.
    """

    reason: Optional[str] = Field(
        default=None,
        title="Reason",
        description="Why the invoice was voided.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class InvoiceSearchOptions(SearchOptions):
    """
    Search and filtering options for querying invoices.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
