from decimal import Decimal
from typing import List, Optional, Type
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .base import BaseManager, ModelManager
from .. import schemas as s, exceptions as exp
from ..database import crud as c

COMMERCIAL_ONLY_FIELDS = ("business_name", "tax_id", "payment_terms_days")


# -----------------------------
# Customer type rules
# -----------------------------
class CustomerRules:
    """Billing and delivery rules shared by all customers. Subclasses override per type."""

    customer_type: s.CustomerTypes

    def display_name(self, customer: s.Customer) -> str:
        return f"{customer.first_name} {customer.last_name}".strip()

    def payment_terms_days(self, customer: s.Customer) -> int:
        """Days from invoice issue until payment is due."""
        return 14

    def minimum_delivery_gallons(self, customer: s.Customer) -> Decimal:
        return Decimal("100.00")

    def price_adjustment_per_gallon(self, customer: s.Customer) -> Decimal:
        """Added to the posted price per gallon. Negative values are discounts."""
        return Decimal("0.000")


class ResidentialRules(CustomerRules):
    """Homeowners: short terms, small minimum, posted price."""

    customer_type = s.CustomerTypes.RESIDENTIAL


class CommercialRules(CustomerRules):
    """Businesses: negotiated net terms, larger minimum, volume discount."""

    customer_type = s.CustomerTypes.COMMERCIAL
    DEFAULT_PAYMENT_TERMS_DAYS = 30
    VOLUME_DISCOUNT_PER_GALLON = Decimal("-0.050")

    def display_name(self, customer: s.Customer) -> str:
        return customer.business_name or super().display_name(customer)

    def payment_terms_days(self, customer: s.Customer) -> int:
        return customer.payment_terms_days or self.DEFAULT_PAYMENT_TERMS_DAYS

    def minimum_delivery_gallons(self, customer: s.Customer) -> Decimal:
        return Decimal("200.00")

    def price_adjustment_per_gallon(self, customer: s.Customer) -> Decimal:
        return self.VOLUME_DISCOUNT_PER_GALLON


CUSTOMER_RULES: dict[s.CustomerTypes, CustomerRules] = {
    s.CustomerTypes.RESIDENTIAL: ResidentialRules(),
    s.CustomerTypes.COMMERCIAL: CommercialRules(),
}


def rules_for(customer: s.Customer) -> CustomerRules:
    return CUSTOMER_RULES[s.CustomerTypes(customer.customer_type)]


# -----------------------------
# Manager
# -----------------------------
class CustomerFactory(
    BaseManager[c.CRUDCustomers, s.CustomerCreate, s.CustomerCreate, s.CustomerUpdate, s.Customer]
):
    object_name = "Customer"

    def __init__(self, model: Type[ModelManager], db: AsyncSession):
        super().__init__(model, db)

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    @staticmethod
    def _check_type_fields(values: dict) -> None:
        customer_type = s.CustomerTypes(values["customer_type"])
        if customer_type == s.CustomerTypes.COMMERCIAL:
            if not values.get("business_name"):
                raise exp.PromethiumInvalidError("Commercial customers require a business_name.", "Customer")
        else:
            extra = [f for f in COMMERCIAL_ONLY_FIELDS if values.get(f) is not None]
            if values.get("purchase_order_required"):
                extra.append("purchase_order_required")
            if extra:
                raise exp.PromethiumInvalidError(
                    f"Only commercial customers may set: {', '.join(extra)}.", "Customer"
                )

    @err
    async def get_by_pid(self, pid: UUID) -> s.Customer:
        return await super().get_by_pid(pid)

    @err
    async def get_by_email(self, email: str) -> Optional[s.Customer]:
        return await c.customers.get_by_email(db=self.db, email=email.lower())

    @err
    async def get_by_type(self, customer_type: s.CustomerTypes, enabled_only: bool = True) -> List[s.Customer]:
        return await c.customers.get_by_type(db=self.db, customer_type=customer_type, enabled_only=enabled_only)

    @err
    async def get_by_town(self, town: str, enabled_only: bool = True) -> List[s.Customer]:
        return await c.customers.get_by_town(db=self.db, town=town, enabled_only=enabled_only)

    @err
    async def create(self, data: s.CustomerCreate) -> s.Customer:
        self._check_type_fields(data.model_dump())
        if data.email:
            data = data.model_copy(update={"email": data.email.lower()})
        return await super().create(data)

    @err
    async def update(self, pid: UUID, data: s.CustomerUpdate) -> s.Customer:
        existing = await self.get_by_pid(pid)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("email"):
            changes["email"] = changes["email"].lower()
        self._check_type_fields(existing.model_dump() | changes)
        return await super().update(pid, s.CustomerUpdate(**changes))

    @err
    async def delete(self, pid: UUID) -> bool:
        """Delete a customer and its tanks. Refused while orders or invoices reference it."""
        await self.get_by_pid(pid)
        return await super().delete(pid)

    @err
    async def search(self, search_options: s.CustomerSearchOptions) -> tuple[int, List[s.Customer]]:
        return await super().search(search_options)

    # -----------------------------
    # Rule helpers
    # -----------------------------
    @staticmethod
    def display_name(customer: s.Customer) -> str:
        return rules_for(customer).display_name(customer)

    @staticmethod
    def payment_terms_days(customer: s.Customer) -> int:
        return rules_for(customer).payment_terms_days(customer)

    @staticmethod
    def minimum_delivery_gallons(customer: s.Customer) -> Decimal:
        return rules_for(customer).minimum_delivery_gallons(customer)

    @staticmethod
    def price_adjustment_per_gallon(customer: s.Customer) -> Decimal:
        return rules_for(customer).price_adjustment_per_gallon(customer)


# Factory function is capital to mimic a class
def CustomerManager(db: AsyncSession):  # noqa NOSONAR(S1542)
    return CustomerFactory(c.customers, db)
