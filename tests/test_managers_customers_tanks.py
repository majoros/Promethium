"""Customer and tank managers: customer-type rules, cascades and the refill projection."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from promethium import exceptions as exp, schemas as s
from promethium.managers import CustomerManager, TankManager
from promethium.managers.customers import CustomerFactory
from promethium.managers.customers import CommercialRules, CustomerRules, ResidentialRules, rules_for
from promethium.managers.tanks import REFILL_AT_CONSUMED_FRACTION, TankFactory


def customer_of(customer_type, **kw) -> s.Customer:
    data = dict(pid=uuid4(), customer_type=customer_type, first_name="Gus", last_name="Pappas",
                street_address="1", town="T", state="NY", postal_code="1")
    data.update(kw)
    return s.Customer(**data)


class TestCustomerRules:
    def test_rules_for_selects_subclass(self):
        assert isinstance(rules_for(customer_of(s.CustomerTypes.RESIDENTIAL)), ResidentialRules)
        assert isinstance(rules_for(customer_of(s.CustomerTypes.COMMERCIAL)), CommercialRules)
        assert issubclass(CommercialRules, CustomerRules)

    def test_residential_defaults(self):
        res = customer_of(s.CustomerTypes.RESIDENTIAL)
        assert CustomerFactory.display_name(res) == "Gus Pappas"
        assert CustomerFactory.payment_terms_days(res) == 14
        assert CustomerFactory.minimum_delivery_gallons(res) == Decimal("100.00")
        assert CustomerFactory.price_adjustment_per_gallon(res) == Decimal("0.000")

    def test_commercial_overrides(self):
        com = customer_of(s.CustomerTypes.COMMERCIAL, business_name="Millbrook Diner")
        assert CustomerFactory.display_name(com) == "Millbrook Diner"
        assert CustomerFactory.payment_terms_days(com) == 30
        assert CustomerFactory.minimum_delivery_gallons(com) == Decimal("200.00")
        assert CustomerFactory.price_adjustment_per_gallon(com) == Decimal("-0.050")

    def test_commercial_negotiated_terms_and_name_fallback(self):
        com = customer_of(s.CustomerTypes.COMMERCIAL, payment_terms_days=45, business_name=None)
        assert CustomerFactory.payment_terms_days(com) == 45
        assert CustomerFactory.display_name(com) == "Gus Pappas"


class TestCustomerManager:
    async def test_create_residential_lowercases_email(self, db):
        customer = await CustomerManager(db).create(
            s.CustomerCreate(first_name="John", last_name="Baker", email="John.Baker@Example.com",
                             street_address="1", town="Millbrook", state="NY", postal_code="12545")
        )
        assert customer.email == "john.baker@example.com"
        assert customer.customer_type == s.CustomerTypes.RESIDENTIAL
        assert customer.tanks == []

    async def test_residential_cannot_carry_commercial_fields(self, build):
        with pytest.raises(exp.PromethiumInvalidError, match="Only commercial"):
            await build.customer(business_name="Shop")
        with pytest.raises(exp.PromethiumInvalidError, match="purchase_order_required"):
            await build.customer(purchase_order_required=True)
        with pytest.raises(exp.PromethiumInvalidError, match="payment_terms_days"):
            await build.customer(payment_terms_days=30)

    async def test_commercial_requires_business_name(self, build):
        with pytest.raises(exp.PromethiumInvalidError, match="business_name"):
            await build.customer(s.CustomerTypes.COMMERCIAL, business_name=None)
        com = await build.customer(s.CustomerTypes.COMMERCIAL, tax_id="12-3456789", payment_terms_days=45,
                                   purchase_order_required=True)
        assert com.purchase_order_required is True and com.payment_terms_days == 45

    async def test_update_revalidates_type_fields(self, db, build):
        res = await build.customer()
        cm = CustomerManager(db)
        with pytest.raises(exp.PromethiumInvalidError):
            await cm.update(res.pid, s.CustomerUpdate(tax_id="x"))
        with pytest.raises(exp.PromethiumInvalidError, match="business_name"):
            await cm.update(res.pid, s.CustomerUpdate(customer_type=s.CustomerTypes.COMMERCIAL))
        com = await cm.update(res.pid, s.CustomerUpdate(customer_type=s.CustomerTypes.COMMERCIAL, business_name="Shop"))
        assert com.customer_type == s.CustomerTypes.COMMERCIAL and com.business_name == "Shop"
        back = await cm.update(com.pid, s.CustomerUpdate(customer_type=s.CustomerTypes.RESIDENTIAL, business_name=None))
        assert back.customer_type == s.CustomerTypes.RESIDENTIAL

    async def test_update_email_lowercased(self, db, build):
        customer = await build.customer()
        updated = await CustomerManager(db).update(customer.pid, s.CustomerUpdate(email="NEW@Example.com"))
        assert updated.email == "new@example.com"

    async def test_reads(self, db, build):
        res = await build.customer(town="Millbrook", last_name="Baker")
        com = await build.customer(s.CustomerTypes.COMMERCIAL, town="Pine Plains", last_name="Pappas")
        disabled = await build.customer(town="Millbrook", enabled=False, last_name="Zed")
        cm = CustomerManager(db)
        assert (await cm.get_by_pid(res.pid)).pid == res.pid
        assert (await cm.get_by_email(res.email.upper())).pid == res.pid
        assert await cm.get_by_email("none@x.com") is None
        assert [c.pid for c in await cm.get_by_type(s.CustomerTypes.COMMERCIAL)] == [com.pid]
        assert [c.pid for c in await cm.get_by_town("millbrook")] == [res.pid]
        assert {c.pid for c in await cm.get_by_town("MILLBROOK", enabled_only=False)} == {res.pid, disabled.pid}
        with pytest.raises(exp.PromethiumNotFoundError):
            await cm.get_by_pid(uuid4())

    async def test_customer_includes_tanks(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        loaded = await CustomerManager(db).get_by_pid(customer.pid)
        assert [t.pid for t in loaded.tanks] == [tank.pid]

    async def test_delete_cascades_to_tanks(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        assert await CustomerManager(db).delete(customer.pid) is True
        with pytest.raises(exp.PromethiumNotFoundError):
            await TankManager(db).get_by_pid(tank.pid)

    async def test_delete_refused_while_orders_exist(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        await build.order(customer, tank)
        with pytest.raises(exp.PromethiumConflictError):
            await CustomerManager(db).delete(customer.pid)
        # Session still usable after the refused delete.
        assert (await CustomerManager(db).get_by_pid(customer.pid)).pid == customer.pid

    async def test_delete_refused_while_invoices_exist(self, db, build):
        customer = await build.customer()
        await build.invoice(customer)
        with pytest.raises(exp.PromethiumConflictError):
            await CustomerManager(db).delete(customer.pid)

    async def test_search_by_type_and_text(self, db, build):
        await build.customer(last_name="Baker")
        await build.customer(s.CustomerTypes.COMMERCIAL, business_name="Millbrook Diner", last_name="Pappas")
        cm = CustomerManager(db)
        total, rows = await cm.search(s.CustomerSearchOptions(filters=[{"id": "customer_type", "value": "COMMERCIAL"}]))
        assert total == 1 and rows[0].business_name == "Millbrook Diner"
        total, rows = await cm.search(s.CustomerSearchOptions(filters=[{"id": "business_name", "value": "diner"}]))
        assert total == 1


class TestTankManager:
    async def test_create_requires_existing_customer(self, db):
        with pytest.raises(exp.PromethiumNotFoundError):
            await TankManager(db).create(
                s.TankCreate(customer_pid=uuid4(), label="X", street_address="1", town="T", state="NY", postal_code="1")
            )

    async def test_label_unique_per_customer(self, build):
        a = await build.customer()
        b = await build.customer()
        await build.tank(a, label="Main")
        with pytest.raises(exp.PromethiumDuplicateError):
            await build.tank(a, label="Main")
        other = await build.tank(b, label="Main")  # same label, different customer is fine
        assert other.label == "Main"

    async def test_update_label_collision(self, db, build):
        customer = await build.customer()
        main = await build.tank(customer, label="Main")
        barn = await build.tank(customer, label="Barn")
        tm = TankManager(db)
        with pytest.raises(exp.PromethiumDuplicateError):
            await tm.update(barn.pid, s.TankUpdate(label="Main"))
        updated = await tm.update(barn.pid, s.TankUpdate(description="Behind the barn", label="Barn"))
        assert updated.description == "Behind the barn"
        assert (await tm.update(main.pid, s.TankUpdate(capacity_gallons=Decimal("330.00")))).capacity_gallons == Decimal("330.00")

    async def test_reads(self, db, build):
        customer = await build.customer(town="Millbrook")
        enabled = await build.tank(customer, label="A")
        disabled = await build.tank(customer, label="B", enabled=False)
        other_town = await build.tank(customer, label="C", town="Amenia")
        tm = TankManager(db)
        assert [t.pid for t in await tm.get_by_customer(customer.pid)] == [enabled.pid, other_town.pid]
        assert len(await tm.get_by_customer(customer.pid, enabled_only=False)) == 3
        assert [t.pid for t in await tm.get_by_town("millbrook")] == [enabled.pid]
        assert {t.pid for t in await tm.get_by_town("Millbrook", enabled_only=False)} == {enabled.pid, disabled.pid}

    async def test_delete(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        tm = TankManager(db)
        assert await tm.delete(tank.pid) is True
        with pytest.raises(exp.PromethiumNotFoundError):
            await tm.delete(tank.pid)

    async def test_delete_refused_while_orders_reference_it(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        await build.order(customer, tank)
        with pytest.raises(exp.PromethiumConflictError):
            await TankManager(db).delete(tank.pid)

    async def test_search(self, db, build):
        customer = await build.customer()
        await build.tank(customer, label="Basement")
        await build.tank(customer, label="Garage")
        total, rows = await TankManager(db).search(s.TankSearchOptions(filters=[{"id": "label", "value": "gar"}]))
        assert total == 1 and rows[0].label == "Garage"


def tank_of(capacity="275.00", usage="4.50", last=None, enabled=True) -> s.Tank:
    return s.Tank(pid=uuid4(), customer_pid=uuid4(), label="T", street_address="1", town="T", state="NY",
                  postal_code="1", capacity_gallons=Decimal(capacity),
                  estimated_daily_usage_gallons=Decimal(usage) if usage else None,
                  last_delivery_on=last, enabled=enabled)


class TestRefillProjection:
    def test_days_between_fills(self):
        assert REFILL_AT_CONSUMED_FRACTION == Decimal("0.75")
        assert TankFactory.estimated_days_between_fills(tank_of("275.00", "4.50")) == 45
        assert TankFactory.estimated_days_between_fills(tank_of("1000.00", "22.00")) == 34
        assert TankFactory.estimated_days_between_fills(tank_of(usage=None)) is None
        assert TankFactory.estimated_days_between_fills(tank_of(usage="0")) is None

    def test_refill_due_on(self):
        last = date(2026, 11, 1)
        assert TankFactory.refill_due_on(tank_of("275.00", "4.50", last)) == last + timedelta(days=45)
        assert TankFactory.refill_due_on(tank_of("275.00", "4.50", None)) is None
        assert TankFactory.refill_due_on(tank_of(usage=None, last=last)) is None

    def test_is_due_for_refill(self):
        today = date(2026, 12, 12)
        due_tank = tank_of("275.00", "4.50", today - timedelta(days=45))
        assert TankFactory.is_due_for_refill(due_tank, today)
        assert not TankFactory.is_due_for_refill(tank_of("275.00", "4.50", today - timedelta(days=10)), today)
        assert not TankFactory.is_due_for_refill(tank_of(usage=None, last=today - timedelta(days=400)), today)

    async def test_get_due_for_refill(self, db, build):
        today = date.today()
        customer = await build.customer()
        overdue = await build.tank(customer, label="Overdue", estimated_daily_usage_gallons=Decimal("6.00"),
                                   last_delivery_on=today - timedelta(days=40))  # due after 34 days
        soon = await build.tank(customer, label="Soon", estimated_daily_usage_gallons=Decimal("4.50"),
                                last_delivery_on=today - timedelta(days=40))  # due after 45 days -> 5 days out
        await build.tank(customer, label="Fine", estimated_daily_usage_gallons=Decimal("1.00"),
                         last_delivery_on=today - timedelta(days=10))
        await build.tank(customer, label="Off", estimated_daily_usage_gallons=Decimal("6.00"),
                         last_delivery_on=today - timedelta(days=90), enabled=False)
        await build.tank(customer, label="Unknown", estimated_daily_usage_gallons=None,
                         last_delivery_on=today - timedelta(days=900))
        tm = TankManager(db)
        assert [t.pid for t in await tm.get_due_for_refill()] == [overdue.pid]
        assert [t.pid for t in await tm.get_due_for_refill(within_days=7)] == [overdue.pid, soon.pid]
        assert [t.pid for t in await tm.get_due_for_refill(as_of=today - timedelta(days=10))] == []
