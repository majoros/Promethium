from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .customers import CustomerFactory
from .delivery_orders import DeliveryOrderFactory
from .invoices import InvoiceFactory
from .tanks import TankFactory
from .. import schemas as s, exceptions as exp
from ..database import crud as c

CENTS = Decimal("0.01")
OPEN_ORDER_STATUSES = (s.OrderStatuses.PENDING, s.OrderStatuses.SCHEDULED, s.OrderStatuses.DISPATCHED)
DEFAULT_RANGE_DAYS = 30
MAX_RANGE_DAYS = 366


def period_bounds(day: date, group_by: s.ReportPeriods) -> tuple[date, date]:
    """First and last day of the day, week (Monday start) or month containing ``day``."""
    if group_by == s.ReportPeriods.WEEK:
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    if group_by == s.ReportPeriods.MONTH:
        start = day.replace(day=1)
        next_month = (start + timedelta(days=32)).replace(day=1)
        return start, next_month - timedelta(days=1)
    return day, day


class ReportFactory:
    """
    Read-only reports built from the other managers' rules. Nothing here writes to
    the database.
    """

    object_name = "Report"

    def __init__(self, db: AsyncSession):
        self.db = db

    err = exp.error_handler_factory(SQLAlchemyError, object_name=object_name)

    # -----------------------------
    # Helpers
    # -----------------------------
    def _resolve_range(self, start_on: Optional[date], end_on: Optional[date]) -> tuple[date, date]:
        end_on = end_on or date.today()
        start_on = start_on or end_on - timedelta(days=DEFAULT_RANGE_DAYS - 1)
        if start_on > end_on:
            raise exp.PromethiumInvalidError("start_on cannot be after end_on.", self.object_name)
        if (end_on - start_on).days >= MAX_RANGE_DAYS:
            raise exp.PromethiumInvalidError(
                f"The report range cannot exceed {MAX_RANGE_DAYS} days.", self.object_name
            )
        return start_on, end_on

    @staticmethod
    def _add_delivery(totals: s.DeliveryTotals, order: s.DeliveryOrder) -> None:
        totals.deliveries += 1
        if order.order_type == s.OrderTypes.EMERGENCY:
            totals.emergency_deliveries += 1
        totals.gallons += order.delivered_gallons or Decimal("0.00")
        totals.sales_amount += DeliveryOrderFactory.compute_subtotal(order, order.customer)

    async def _customers_by_pid(self, pids) -> Dict[UUID, s.Customer]:
        pids = list({pid for pid in pids})
        if not pids:
            return {}
        customers = await c.customers.get_multiple(db=self.db, pids=pids)
        return {customer.pid: customer for customer in customers}

    @staticmethod
    def _driver_name(order: s.DeliveryOrder) -> str:
        if order.driver is None:
            return "Unassigned"
        return f"{order.driver.first_name} {order.driver.last_name}".strip()

    # -----------------------------
    # Reports
    # -----------------------------
    @err
    async def deliveries(
        self,
        start_on: Optional[date] = None,
        end_on: Optional[date] = None,
        group_by: s.ReportPeriods = s.ReportPeriods.DAY,
    ) -> s.DeliveriesReport:
        """Completed deliveries in the range, bucketed by day, week or month."""
        start_on, end_on = self._resolve_range(start_on, end_on)
        orders = await c.delivery_orders.get_delivered_between(db=self.db, start_on=start_on, end_on=end_on)

        report = s.DeliveriesReport(start_on=start_on, end_on=end_on, group_by=group_by)
        buckets: Dict[date, s.DeliveryPeriodRow] = {}
        for order in orders:
            period_start, period_end = period_bounds(order.delivered_at.date(), group_by)
            row = buckets.get(period_start)
            if row is None:
                row = buckets[period_start] = s.DeliveryPeriodRow(period_start=period_start, period_end=period_end)
            self._add_delivery(row, order)
            self._add_delivery(report, order)

        report.rows = [buckets[key] for key in sorted(buckets)]
        return report

    @err
    async def driver_activity(
        self,
        start_on: Optional[date] = None,
        end_on: Optional[date] = None,
    ) -> s.DriverActivityReport:
        """Completed deliveries in the range, grouped by driver."""
        start_on, end_on = self._resolve_range(start_on, end_on)
        orders = await c.delivery_orders.get_delivered_between(db=self.db, start_on=start_on, end_on=end_on)

        report = s.DriverActivityReport(start_on=start_on, end_on=end_on)
        by_driver: Dict[Optional[UUID], s.DriverActivityRow] = {}
        for order in orders:
            row = by_driver.get(order.driver_pid)
            if row is None:
                row = by_driver[order.driver_pid] = s.DriverActivityRow(
                    driver_pid=order.driver_pid, driver_name=self._driver_name(order)
                )
            self._add_delivery(row, order)
            self._add_delivery(report, order)

        for row in by_driver.values():
            if row.deliveries:
                row.average_gallons = (row.gallons / row.deliveries).quantize(CENTS, rounding=ROUND_HALF_UP)

        report.rows = sorted(by_driver.values(), key=lambda r: (-r.gallons, r.driver_name))
        return report

    @err
    async def receivables(self, as_of: Optional[date] = None) -> s.ReceivablesReport:
        """Open invoice balances per customer, with aging, as of a date."""
        as_of = as_of or date.today()
        invoices = await c.invoices.get_open(db=self.db)

        customers = await self._customers_by_pid(invoice.customer_pid for invoice in invoices)

        report = s.ReceivablesReport(as_of=as_of)
        by_customer: Dict[UUID, s.ReceivablesRow] = {}
        for invoice in invoices:
            balance = InvoiceFactory.balance_due(invoice)
            if balance <= 0:
                continue

            row = by_customer.get(invoice.customer_pid)
            if row is None:
                customer = customers[invoice.customer_pid]
                row = by_customer[invoice.customer_pid] = s.ReceivablesRow(
                    customer_pid=invoice.customer_pid,
                    customer_name=CustomerFactory.display_name(customer),
                    customer_type=customer.customer_type,
                )

            row.open_invoices += 1
            row.invoiced_total += invoice.total
            row.amount_paid += InvoiceFactory.amount_paid(invoice)
            row.balance_due += balance
            if row.oldest_due_on is None or invoice.due_on < row.oldest_due_on:
                row.oldest_due_on = invoice.due_on

            days_past_due = (as_of - invoice.due_on).days
            if days_past_due <= 0:
                report.aging.current += balance
            elif days_past_due <= 30:
                report.aging.days_1_30 += balance
            elif days_past_due <= 60:
                report.aging.days_31_60 += balance
            else:
                report.aging.over_60 += balance
            if days_past_due > 0:
                row.overdue_balance += balance
                report.overdue_balance += balance

            report.open_invoices += 1
            report.balance_due += balance

        report.customers = len(by_customer)
        report.rows = sorted(by_customer.values(), key=lambda r: (-r.balance_due, r.customer_name))
        return report

    @err
    async def refill_projection(
        self, as_of: Optional[date] = None, within_days: int = 14
    ) -> s.RefillProjectionReport:
        """Tanks projected to run low within the horizon, flagging those with an order already open."""
        as_of = as_of or date.today()
        if within_days < 0:
            raise exp.PromethiumInvalidError("within_days cannot be negative.", self.object_name)

        tanks = await TankFactory(c.tanks, self.db).get_due_for_refill(as_of=as_of, within_days=within_days)

        open_orders: Dict[UUID, str] = {}
        for status in OPEN_ORDER_STATUSES:
            for order in await c.delivery_orders.get_by_status(db=self.db, status=status):
                open_orders.setdefault(order.tank_pid, order.order_number)

        customers = await self._customers_by_pid(tank.customer_pid for tank in tanks)

        report = s.RefillProjectionReport(as_of=as_of, within_days=within_days)
        for tank in tanks:
            due_on = TankFactory.refill_due_on(tank)
            days_since_fill = max((as_of - tank.last_delivery_on).days, 0)
            consumed = (tank.estimated_daily_usage_gallons * days_since_fill).quantize(CENTS, rounding=ROUND_HALF_UP)
            needed = min(consumed, tank.capacity_gallons)
            open_order_number = open_orders.get(tank.pid)

            report.rows.append(
                s.RefillProjectionRow(
                    tank_pid=tank.pid,
                    customer_pid=tank.customer_pid,
                    customer_name=CustomerFactory.display_name(customers[tank.customer_pid]),
                    tank_label=tank.label,
                    street_address=tank.street_address,
                    town=tank.town,
                    capacity_gallons=tank.capacity_gallons,
                    estimated_daily_usage_gallons=tank.estimated_daily_usage_gallons,
                    last_delivery_on=tank.last_delivery_on,
                    refill_due_on=due_on,
                    days_until_due=(due_on - as_of).days,
                    estimated_gallons_needed=needed,
                    open_order_number=open_order_number,
                )
            )
            report.tanks += 1
            if open_order_number is None:
                report.tanks_without_order += 1
            report.estimated_gallons_needed += needed

        return report


# Factory function is capital to mimic a class
def ReportManager(db: AsyncSession):  # noqa NOSONAR(S1542)
    return ReportFactory(db)
