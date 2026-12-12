"""Report manager: the four reports computed from real rows written through the other managers."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from promethium import exceptions as exp, schemas as s
from promethium.managers import InvoiceManager, ReportManager
from promethium.managers.reports import DEFAULT_RANGE_DAYS, MAX_RANGE_DAYS, ReportFactory, period_bounds

TODAY = date.today()


def at(day: date, hour: int = 12) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=UTC)


class TestPeriodBounds:
    def test_day(self):
        assert period_bounds(date(2026, 12, 12), s.ReportPeriods.DAY) == (date(2026, 12, 12), date(2026, 12, 12))

    def test_week_starts_monday(self):
        assert period_bounds(date(2026, 12, 12), s.ReportPeriods.WEEK) == (date(2026, 12, 7), date(2026, 12, 13))
        assert period_bounds(date(2026, 12, 7), s.ReportPeriods.WEEK) == (date(2026, 12, 7), date(2026, 12, 13))
        assert period_bounds(date(2026, 12, 13), s.ReportPeriods.WEEK) == (date(2026, 12, 7), date(2026, 12, 13))

    @pytest.mark.parametrize(
        "day, start, end",
        [
            (date(2026, 12, 12), date(2026, 12, 1), date(2026, 12, 31)),
            (date(2026, 1, 31), date(2026, 1, 1), date(2026, 1, 31)),
            (date(2028, 2, 10), date(2028, 2, 1), date(2028, 2, 29)),
            (date(2027, 2, 10), date(2027, 2, 1), date(2027, 2, 28)),
        ],
    )
    def test_month(self, day, start, end):
        assert period_bounds(day, s.ReportPeriods.MONTH) == (start, end)


class TestRangeValidation:
    async def test_defaults_to_the_last_thirty_days(self, db):
        report = await ReportManager(db).deliveries()
        assert report.end_on == TODAY
        assert report.start_on == TODAY - timedelta(days=DEFAULT_RANGE_DAYS - 1)
        assert report.rows == [] and report.deliveries == 0

    async def test_start_after_end_rejected(self, db):
        with pytest.raises(exp.PromethiumInvalidError, match="start_on"):
            await ReportManager(db).deliveries(start_on=TODAY, end_on=TODAY - timedelta(days=1))

    async def test_range_cap(self, db):
        rm = ReportManager(db)
        with pytest.raises(exp.PromethiumInvalidError, match=str(MAX_RANGE_DAYS)):
            await rm.driver_activity(start_on=TODAY - timedelta(days=MAX_RANGE_DAYS), end_on=TODAY)
        ok = await rm.driver_activity(start_on=TODAY - timedelta(days=MAX_RANGE_DAYS - 1), end_on=TODAY)
        assert ok.deliveries == 0

    async def test_negative_horizon_rejected(self, db):
        with pytest.raises(exp.PromethiumInvalidError, match="within_days"):
            await ReportManager(db).refill_projection(within_days=-1)

    def test_manager_is_read_only_wrapper(self, db):
        assert isinstance(ReportManager(db), ReportFactory)
        assert ReportFactory.object_name == "Report"


@pytest.fixture
async def deliveries(build):
    """
    Three completed deliveries plus one open and one cancelled order.

    res / Mike: 100 gal will-call today (438.90) and 100 gal emergency yesterday (488.90)
    com / Sara: 200 gal automatic today (867.80)
    """
    res = await build.customer(first_name="Jo", last_name="Baker")
    com = await build.customer(s.CustomerTypes.COMMERCIAL, business_name="Millbrook Diner")
    res_tank = await build.tank(res)
    com_tank = await build.tank(com, capacity_gallons=Decimal("1000.00"))
    mike = await build.driver(first_name="Mike", last_name="Morgan")
    sara = await build.driver(first_name="Sara", last_name="Singh")
    truck = await build.truck()
    yesterday = TODAY - timedelta(days=1)

    a = await build.delivered_order(res, res_tank, mike, truck, gallons="100.00", delivered_at=at(TODAY, 9))
    b = await build.delivered_order(res, res_tank, mike, truck, gallons="100.00", order_type=s.OrderTypes.EMERGENCY,
                                    delivered_at=at(yesterday, 16), create_invoice=False)
    c = await build.delivered_order(com, com_tank, sara, truck, gallons="200.00", order_type=s.OrderTypes.AUTOMATIC,
                                    delivered_at=at(TODAY, 11))
    await build.order(res, res_tank)  # pending, must not count
    return dict(res=res, com=com, res_tank=res_tank, com_tank=com_tank, mike=mike, sara=sara, truck=truck,
                orders=(a, b, c), yesterday=yesterday)


class TestDeliveriesReport:
    async def test_daily_buckets_and_totals(self, db, deliveries):
        report = await ReportManager(db).deliveries(start_on=TODAY - timedelta(days=7), end_on=TODAY)
        assert report.group_by == s.ReportPeriods.DAY
        assert report.deliveries == 3
        assert report.emergency_deliveries == 1
        assert report.gallons == Decimal("400.00")
        assert report.sales_amount == Decimal("438.90") + Decimal("488.90") + Decimal("867.80")
        assert [row.period_start for row in report.rows] == [deliveries["yesterday"], TODAY]
        yesterday_row, today_row = report.rows
        assert yesterday_row.deliveries == 1 and yesterday_row.emergency_deliveries == 1
        assert yesterday_row.sales_amount == Decimal("488.90")
        assert today_row.deliveries == 2 and today_row.gallons == Decimal("300.00")
        assert today_row.period_end == TODAY

    async def test_range_excludes_outside_days(self, db, deliveries):
        report = await ReportManager(db).deliveries(start_on=TODAY, end_on=TODAY)
        assert report.deliveries == 2
        assert report.sales_amount == Decimal("438.90") + Decimal("867.80")

    async def test_month_bucket_spans_period(self, db, deliveries):
        report = await ReportManager(db).deliveries(start_on=TODAY - timedelta(days=7), end_on=TODAY,
                                                    group_by=s.ReportPeriods.MONTH)
        assert report.deliveries == 3
        assert len(report.rows) in (1, 2)  # one month, or two when yesterday fell in the prior month
        assert all(row.period_start.day == 1 for row in report.rows)
        assert sum(row.deliveries for row in report.rows) == 3

    async def test_week_bucket(self, db, deliveries):
        report = await ReportManager(db).deliveries(start_on=TODAY - timedelta(days=7), end_on=TODAY,
                                                    group_by=s.ReportPeriods.WEEK)
        assert all(row.period_start.weekday() == 0 for row in report.rows)
        assert all((row.period_end - row.period_start).days == 6 for row in report.rows)
        assert sum(row.gallons for row in report.rows) == Decimal("400.00")

    async def test_sales_follow_the_pricing_rules(self, db, deliveries):
        # 200 gal automatic for a commercial account: 4.389 - 0.050 discount
        report = await ReportManager(db).deliveries(start_on=TODAY, end_on=TODAY)
        invoice = await InvoiceManager(db).get_by_order(deliveries["orders"][2].pid)
        assert invoice.subtotal == Decimal("867.80")
        assert report.sales_amount - Decimal("438.90") == invoice.subtotal


class TestDriverActivityReport:
    async def test_rows_per_driver_sorted_by_gallons(self, db, deliveries):
        report = await ReportManager(db).driver_activity(start_on=TODAY - timedelta(days=7), end_on=TODAY)
        assert report.deliveries == 3 and report.gallons == Decimal("400.00")
        # Equal gallons: the tie is broken by name.
        assert [row.driver_name for row in report.rows] == ["Mike Morgan", "Sara Singh"]
        mike, sara = report.rows
        assert sara.driver_pid == deliveries["sara"].pid
        assert sara.deliveries == 1 and sara.gallons == Decimal("200.00") and sara.average_gallons == Decimal("200.00")
        assert mike.deliveries == 2 and mike.emergency_deliveries == 1
        assert mike.gallons == Decimal("200.00") and mike.average_gallons == Decimal("100.00")
        assert mike.sales_amount == Decimal("438.90") + Decimal("488.90")

    async def test_deleted_driver_shows_as_unassigned(self, db, deliveries):
        from promethium.managers import UserManager

        await UserManager(db).delete(deliveries["mike"].pid)
        report = await ReportManager(db).driver_activity(start_on=TODAY - timedelta(days=7), end_on=TODAY)
        names = {row.driver_name: row for row in report.rows}
        assert set(names) == {"Sara Singh", "Unassigned"}
        assert names["Unassigned"].driver_pid is None and names["Unassigned"].deliveries == 2

    async def test_empty_range(self, db, deliveries):
        report = await ReportManager(db).driver_activity(start_on=TODAY - timedelta(days=60), end_on=TODAY - timedelta(days=30))
        assert report.rows == [] and report.deliveries == 0


class TestReceivablesReport:
    async def test_balances_and_aging(self, db, build):
        res = await build.customer(first_name="Jo", last_name="Baker")
        com = await build.customer(s.CustomerTypes.COMMERCIAL, business_name="Millbrook Diner")
        current = await build.invoice(res, "438.90")                                                  # due in 14 days
        partly = await build.invoice(res, "100.00", issued_on=TODAY - timedelta(days=24), due_on=TODAY - timedelta(days=10))
        await build.payment(partly, "40.00")                                                           # 60 overdue
        aged = await build.invoice(com, "867.80", issued_on=TODAY - timedelta(days=75), due_on=TODAY - timedelta(days=45))
        ancient = await build.invoice(com, "10.00", issued_on=TODAY - timedelta(days=120), due_on=TODAY - timedelta(days=90))
        settled = await build.invoice(com, "500.00")
        await build.payment(settled, "500.00")                                                          # paid, excluded
        void = await build.invoice(res, "999.00")
        await InvoiceManager(db).void(void.pid)                                                        # void, excluded

        report = await ReportManager(db).receivables()
        assert report.as_of == TODAY
        assert report.customers == 2
        assert report.open_invoices == 4
        assert report.balance_due == Decimal("438.90") + Decimal("60.00") + Decimal("867.80") + Decimal("10.00")
        assert report.overdue_balance == Decimal("60.00") + Decimal("867.80") + Decimal("10.00")
        assert report.aging.current == Decimal("438.90")
        assert report.aging.days_1_30 == Decimal("60.00")
        assert report.aging.days_31_60 == Decimal("867.80")
        assert report.aging.over_60 == Decimal("10.00")

        diner, jo = report.rows
        assert diner.customer_name == "Millbrook Diner" and diner.customer_type == s.CustomerTypes.COMMERCIAL
        assert diner.open_invoices == 2 and diner.balance_due == Decimal("877.80")
        assert diner.oldest_due_on == TODAY - timedelta(days=90)
        assert jo.customer_name == "Jo Baker"
        assert jo.invoiced_total == Decimal("538.90") and jo.amount_paid == Decimal("40.00")
        assert jo.balance_due == Decimal("498.90") and jo.overdue_balance == Decimal("60.00")
        assert jo.oldest_due_on == TODAY - timedelta(days=10)

    async def test_as_of_moves_the_aging(self, db, build):
        res = await build.customer()
        await build.invoice(res, "100.00", issued_on=TODAY - timedelta(days=20), due_on=TODAY - timedelta(days=10))
        rm = ReportManager(db)
        before_due = await rm.receivables(as_of=TODAY - timedelta(days=15))
        assert before_due.overdue_balance == Decimal("0.00") and before_due.aging.current == Decimal("100.00")
        later = await rm.receivables(as_of=TODAY + timedelta(days=60))
        assert later.aging.over_60 == Decimal("100.00")

    async def test_empty(self, db):
        report = await ReportManager(db).receivables()
        assert report.rows == [] and report.customers == 0 and report.balance_due == Decimal("0.00")


class TestRefillProjectionReport:
    async def test_due_tanks_with_open_order_flag(self, db, build):
        res = await build.customer(first_name="Jo", last_name="Baker")
        com = await build.customer(s.CustomerTypes.COMMERCIAL, business_name="Millbrook Diner")
        overdue = await build.tank(res, label="Basement", estimated_daily_usage_gallons=Decimal("6.00"),
                                   last_delivery_on=TODAY - timedelta(days=40))   # due after 34 days: 6 days overdue
        soon = await build.tank(com, label="Main", capacity_gallons=Decimal("1000.00"),
                                estimated_daily_usage_gallons=Decimal("22.00"),
                                last_delivery_on=TODAY - timedelta(days=30))      # due after 34 days: in 4 days
        await build.tank(res, label="Barn", estimated_daily_usage_gallons=Decimal("1.00"),
                         last_delivery_on=TODAY - timedelta(days=10))             # not due for months
        await build.tank(res, label="Off", estimated_daily_usage_gallons=Decimal("6.00"),
                         last_delivery_on=TODAY - timedelta(days=60), enabled=False)
        driver, truck = await build.driver(), await build.truck()
        open_order = await build.order(com, soon, gallons="600.00", driver=driver, truck=truck,
                                       scheduled_on=TODAY + timedelta(days=1))
        cancelled = await build.order(res, overdue)
        from promethium.managers import DeliveryOrderManager
        await DeliveryOrderManager(db).cancel(cancelled.pid)  # a cancelled order is not an open one

        report = await ReportManager(db).refill_projection(within_days=14)
        assert report.as_of == TODAY and report.within_days == 14
        assert report.tanks == 2 and report.tanks_without_order == 1
        assert [row.tank_label for row in report.rows] == ["Basement", "Main"]

        basement, main = report.rows
        assert basement.customer_name == "Jo Baker" and basement.customer_pid == res.pid
        assert basement.days_until_due == -6
        assert basement.refill_due_on == TODAY - timedelta(days=6)
        assert basement.estimated_gallons_needed == Decimal("240.00")  # 6 gal/day * 40 days
        assert basement.open_order_number is None

        assert main.customer_name == "Millbrook Diner" and main.tank_pid == soon.pid
        assert main.days_until_due == 4
        assert main.estimated_gallons_needed == Decimal("660.00")
        assert main.open_order_number == open_order.order_number
        assert report.estimated_gallons_needed == Decimal("900.00")

    async def test_consumption_is_capped_at_capacity(self, db, build):
        res = await build.customer()
        await build.tank(res, estimated_daily_usage_gallons=Decimal("6.00"), last_delivery_on=TODAY - timedelta(days=400))
        report = await ReportManager(db).refill_projection()
        assert report.rows[0].estimated_gallons_needed == Decimal("275.00")

    async def test_horizon_zero_only_includes_already_due(self, db, build):
        res = await build.customer()
        await build.tank(res, label="Soon", estimated_daily_usage_gallons=Decimal("4.50"),
                         last_delivery_on=TODAY - timedelta(days=40))  # due in 5 days
        rm = ReportManager(db)
        assert (await rm.refill_projection(within_days=0)).tanks == 0
        assert (await rm.refill_projection(within_days=5)).tanks == 1
        assert (await rm.refill_projection(as_of=TODAY + timedelta(days=5), within_days=0)).tanks == 1
