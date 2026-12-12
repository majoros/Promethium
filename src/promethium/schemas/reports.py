from datetime import UTC, date, datetime as dt
from decimal import Decimal
from enum import Enum
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .customers import CustomerTypes


class ReportPeriods(str, Enum):
    """
    How delivery figures are bucketed over time.
    """

    DAY = "DAY"
    WEEK = "WEEK"
    MONTH = "MONTH"


class ReportBase(BaseModel):
    """
    Shared fields for every report.
    """

    generated_at: dt = Field(
        default_factory=lambda: dt.now(UTC),
        title="Generated At",
        description="Timestamp the report was produced.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DateRangeReport(ReportBase):
    """
    Shared fields for reports that cover an inclusive date range.
    """

    start_on: date = Field(
        title="Start On",
        description="First day covered by the report (inclusive).",
    )

    end_on: date = Field(
        title="End On",
        description="Last day covered by the report (inclusive).",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveryTotals(BaseModel):
    """
    Delivery counts and volumes shared by report summaries and rows.
    """

    deliveries: int = Field(
        default=0,
        title="Deliveries",
        description="Number of completed deliveries.",
    )

    emergency_deliveries: int = Field(
        default=0,
        title="Emergency Deliveries",
        description="Completed deliveries that were emergency orders.",
    )

    gallons: Decimal = Field(
        default=Decimal("0.00"),
        title="Gallons",
        description="Total gallons delivered.",
    )

    sales_amount: Decimal = Field(
        default=Decimal("0.00"),
        title="Sales Amount",
        description="Delivered gallons priced at each order's unit price (posted price, "
        "order-type surcharge and customer-type adjustment), before tax.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


# -----------------------------
# Deliveries by period
# -----------------------------
class DeliveryPeriodRow(DeliveryTotals):
    """
    Delivery figures for one day, week or month.
    """

    period_start: date = Field(
        title="Period Start",
        description="First day of the bucket.",
    )

    period_end: date = Field(
        title="Period End",
        description="Last day of the bucket (inclusive).",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DeliveriesReport(DateRangeReport, DeliveryTotals):
    """
    Completed deliveries over a date range, bucketed by period.
    """

    group_by: ReportPeriods = Field(
        title="Group By",
        description="Bucket size used for the rows.",
    )

    rows: List[DeliveryPeriodRow] = Field(
        default_factory=list,
        title="Rows",
        description="One row per period that had at least one delivery, oldest first.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


# -----------------------------
# Driver activity
# -----------------------------
class DriverActivityRow(DeliveryTotals):
    """
    Delivery figures for one driver.
    """

    driver_pid: Optional[UUID] = Field(
        default=None,
        title="Driver PID",
        description="Identifier of the driver. Null when the order no longer has a driver.",
    )

    driver_name: str = Field(
        title="Driver Name",
        description="Driver's full name.",
    )

    average_gallons: Decimal = Field(
        default=Decimal("0.00"),
        title="Average Gallons",
        description="Average gallons per delivery.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DriverActivityReport(DateRangeReport, DeliveryTotals):
    """
    Completed deliveries over a date range, grouped by driver.
    """

    rows: List[DriverActivityRow] = Field(
        default_factory=list,
        title="Rows",
        description="One row per driver, most gallons first.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


# -----------------------------
# Receivables
# -----------------------------
class ReceivablesAging(BaseModel):
    """
    Open balances bucketed by how many days past due they are.
    """

    current: Decimal = Field(
        default=Decimal("0.00"),
        title="Current",
        description="Balance not yet due.",
    )

    days_1_30: Decimal = Field(
        default=Decimal("0.00"),
        title="1-30 Days",
        description="Balance 1 to 30 days past due.",
    )

    days_31_60: Decimal = Field(
        default=Decimal("0.00"),
        title="31-60 Days",
        description="Balance 31 to 60 days past due.",
    )

    over_60: Decimal = Field(
        default=Decimal("0.00"),
        title="Over 60 Days",
        description="Balance more than 60 days past due.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class ReceivablesRow(BaseModel):
    """
    Outstanding balance for one customer.
    """

    customer_pid: UUID = Field(
        title="Customer PID",
        description="Identifier of the customer.",
    )

    customer_name: str = Field(
        title="Customer Name",
        description="Business name for commercial accounts, otherwise the contact's name.",
    )

    customer_type: CustomerTypes = Field(
        title="Customer Type",
        description="Residential or commercial.",
    )

    open_invoices: int = Field(
        default=0,
        title="Open Invoices",
        description="Invoices that still carry a balance.",
    )

    invoiced_total: Decimal = Field(
        default=Decimal("0.00"),
        title="Invoiced Total",
        description="Sum of the open invoices' totals.",
    )

    amount_paid: Decimal = Field(
        default=Decimal("0.00"),
        title="Amount Paid",
        description="Payments applied to the open invoices.",
    )

    balance_due: Decimal = Field(
        default=Decimal("0.00"),
        title="Balance Due",
        description="Invoiced total less payments.",
    )

    overdue_balance: Decimal = Field(
        default=Decimal("0.00"),
        title="Overdue Balance",
        description="Portion of the balance that is past its due date.",
    )

    oldest_due_on: Optional[date] = Field(
        default=None,
        title="Oldest Due On",
        description="Earliest due date among the open invoices.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class ReceivablesReport(ReportBase):
    """
    Outstanding customer balances as of a date.
    """

    as_of: date = Field(
        title="As Of",
        description="Date the balances and aging are measured against.",
    )

    customers: int = Field(
        default=0,
        title="Customers",
        description="Customers with a balance due.",
    )

    open_invoices: int = Field(
        default=0,
        title="Open Invoices",
        description="Invoices that still carry a balance.",
    )

    balance_due: Decimal = Field(
        default=Decimal("0.00"),
        title="Balance Due",
        description="Total outstanding across all customers.",
    )

    overdue_balance: Decimal = Field(
        default=Decimal("0.00"),
        title="Overdue Balance",
        description="Total past due across all customers.",
    )

    aging: ReceivablesAging = Field(
        default_factory=ReceivablesAging,
        title="Aging",
        description="Outstanding balance by days past due.",
    )

    rows: List[ReceivablesRow] = Field(
        default_factory=list,
        title="Rows",
        description="One row per customer with a balance, largest balance first.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


# -----------------------------
# Refill projection
# -----------------------------
class RefillProjectionRow(BaseModel):
    """
    One tank that is projected to need oil.
    """

    tank_pid: UUID = Field(
        title="Tank PID",
        description="Identifier of the tank.",
    )

    customer_pid: UUID = Field(
        title="Customer PID",
        description="Identifier of the tank's customer.",
    )

    customer_name: str = Field(
        title="Customer Name",
        description="Business name for commercial accounts, otherwise the contact's name.",
    )

    tank_label: str = Field(
        title="Tank Label",
        description="The customer's label for the tank.",
    )

    street_address: str = Field(
        title="Street Address",
        description="Delivery street address.",
    )

    town: str = Field(
        title="Town",
        description="Delivery town.",
    )

    capacity_gallons: Decimal = Field(
        title="Capacity (gallons)",
        description="Tank size in gallons.",
    )

    estimated_daily_usage_gallons: Decimal = Field(
        title="Estimated Daily Usage (gallons)",
        description="Average gallons burned per day.",
    )

    last_delivery_on: date = Field(
        title="Last Delivery On",
        description="Date of the most recent delivery.",
    )

    refill_due_on: date = Field(
        title="Refill Due On",
        description="Projected date the tank needs oil.",
    )

    days_until_due: int = Field(
        title="Days Until Due",
        description="Days from the report date until the refill is due. Negative when overdue.",
    )

    estimated_gallons_needed: Decimal = Field(
        title="Estimated Gallons Needed",
        description="Gallons estimated to have been consumed since the last delivery, capped at capacity.",
    )

    open_order_number: Optional[str] = Field(
        default=None,
        title="Open Order Number",
        description="Number of an order already pending, scheduled or dispatched for this tank, if any.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class RefillProjectionReport(ReportBase):
    """
    Tanks projected to need a refill within a horizon.
    """

    as_of: date = Field(
        title="As Of",
        description="Date the projection is measured from.",
    )

    within_days: int = Field(
        title="Within Days",
        description="Horizon in days after as_of.",
    )

    tanks: int = Field(
        default=0,
        title="Tanks",
        description="Tanks due within the horizon.",
    )

    tanks_without_order: int = Field(
        default=0,
        title="Tanks Without Order",
        description="Due tanks that do not yet have an open order.",
    )

    estimated_gallons_needed: Decimal = Field(
        default=Decimal("0.00"),
        title="Estimated Gallons Needed",
        description="Total estimated gallons across the due tanks.",
    )

    rows: List[RefillProjectionRow] = Field(
        default_factory=list,
        title="Rows",
        description="One row per due tank, soonest due first.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
