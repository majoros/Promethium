from datetime import datetime as dt
from enum import Enum
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions
from .tanks import Tank


class CustomerTypes(str, Enum):
    """
    Customer categories. Billing terms and minimums differ by type.
    """

    RESIDENTIAL = "RESIDENTIAL"
    COMMERCIAL = "COMMERCIAL"


class CustomerBase(BaseModel):
    """
    Shared fields for customer objects.
    """

    customer_type: CustomerTypes = Field(
        default=CustomerTypes.RESIDENTIAL,
        title="Customer Type",
        description="Residential or commercial account.",
    )

    first_name: str = Field(
        max_length=100,
        title="First Name",
        description="Contact's given name. For commercial accounts, the primary contact.",
    )

    last_name: str = Field(
        max_length=100,
        title="Last Name",
        description="Contact's family name.",
    )

    email: Optional[str] = Field(
        default=None,
        max_length=255,
        title="Email",
        description="Contact email address.",
    )

    phone: Optional[str] = Field(
        default=None,
        max_length=32,
        title="Phone",
        description="Contact phone number.",
    )

    street_address: str = Field(
        max_length=255,
        title="Street Address",
        description="Billing / mailing street address. Delivery addresses are on tanks.",
    )

    town: str = Field(
        max_length=100,
        title="Town",
        description="Billing town or city.",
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

    notes: Optional[str] = Field(
        default=None,
        title="Notes",
        description="Free-form account notes.",
    )

    business_name: Optional[str] = Field(
        default=None,
        max_length=150,
        title="Business Name",
        description="Legal or trade name. Commercial accounts only.",
    )

    tax_id: Optional[str] = Field(
        default=None,
        max_length=32,
        title="Tax ID",
        description="Tax identification number. Commercial accounts only.",
    )

    payment_terms_days: Optional[int] = Field(
        default=None,
        ge=0,
        le=120,
        title="Payment Terms (days)",
        description="Negotiated net payment terms. Commercial accounts only.",
    )

    purchase_order_required: bool = Field(
        default=False,
        title="Purchase Order Required",
        description="Whether a PO number must accompany each order. Commercial accounts only.",
    )

    enabled: bool = Field(
        default=True,
        title="Enabled",
        description="Whether the account is active.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class CustomerCreate(CustomerBase):
    """
    API payload for creating a customer.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class CustomerUpdate(BaseModel):
    """
    API payload for partially updating a customer.
    """

    customer_type: Optional[CustomerTypes] = Field(
        default=None,
        title="Customer Type",
        description="Updated account type.",
    )

    first_name: Optional[str] = Field(
        default=None,
        max_length=100,
        title="First Name",
        description="Updated given name.",
    )

    last_name: Optional[str] = Field(
        default=None,
        max_length=100,
        title="Last Name",
        description="Updated family name.",
    )

    email: Optional[str] = Field(
        default=None,
        max_length=255,
        title="Email",
        description="Updated contact email.",
    )

    phone: Optional[str] = Field(
        default=None,
        max_length=32,
        title="Phone",
        description="Updated contact phone.",
    )

    street_address: Optional[str] = Field(
        default=None,
        max_length=255,
        title="Street Address",
        description="Updated billing street address.",
    )

    town: Optional[str] = Field(
        default=None,
        max_length=100,
        title="Town",
        description="Updated billing town.",
    )

    state: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=2,
        title="State",
        description="Updated state code.",
    )

    postal_code: Optional[str] = Field(
        default=None,
        max_length=10,
        title="Postal Code",
        description="Updated ZIP code.",
    )

    notes: Optional[str] = Field(
        default=None,
        title="Notes",
        description="Updated account notes.",
    )

    business_name: Optional[str] = Field(
        default=None,
        max_length=150,
        title="Business Name",
        description="Updated business name.",
    )

    tax_id: Optional[str] = Field(
        default=None,
        max_length=32,
        title="Tax ID",
        description="Updated tax identification number.",
    )

    payment_terms_days: Optional[int] = Field(
        default=None,
        ge=0,
        le=120,
        title="Payment Terms (days)",
        description="Updated payment terms.",
    )

    purchase_order_required: Optional[bool] = Field(
        default=None,
        title="Purchase Order Required",
        description="Updated PO requirement.",
    )

    enabled: Optional[bool] = Field(
        default=None,
        title="Enabled",
        description="Enable/disable the account.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class Customer(CustomerBase):
    """
    Full customer representation returned by the API.
    """

    pid: UUID = Field(
        title="PID",
        description="Unique identifier for this customer object.",
    )

    tanks: List[Tank] = Field(
        default_factory=list,
        title="Tanks",
        description="The customer's tanks (if included).",
    )

    created_at: Optional[dt] = Field(
        default=None,
        title="Created At",
        description="Timestamp when the customer record was created.",
    )

    updated_at: Optional[dt] = Field(
        default=None,
        title="Updated At",
        description="Timestamp when the customer record was last updated.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class CustomerSearchOptions(SearchOptions):
    """
    Search and filtering options for querying customers.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
