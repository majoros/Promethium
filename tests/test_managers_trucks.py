"""Truck manager: fleet numbers, capacity checks and active trucks."""

from decimal import Decimal
from uuid import uuid4

import pytest

from promethium import exceptions as exp, schemas as s
from promethium.managers import TruckManager
from promethium.managers.trucks import TruckFactory


def truck_of(capacity="2800.00", enabled=True) -> s.Truck:
    return s.Truck(pid=uuid4(), truck_number="T-01", capacity_gallons=Decimal(capacity), enabled=enabled)


class TestCanCarry:
    def test_within_capacity(self):
        assert TruckFactory.can_carry(truck_of("2800.00"), Decimal("2800.00"))
        assert TruckFactory.can_carry(truck_of("2800.00"), Decimal("1.00"))

    def test_over_capacity(self):
        assert not TruckFactory.can_carry(truck_of("1500.00"), Decimal("1500.01"))

    def test_disabled_truck_cannot_carry(self):
        assert not TruckFactory.can_carry(truck_of("2800.00", enabled=False), Decimal("1.00"))


class TestTruckManager:
    async def test_create_and_get(self, db, build):
        truck = await build.truck(truck_number="T-01", make="International", model="MV607", model_year=2019)
        tm = TruckManager(db)
        assert (await tm.get_by_pid(truck.pid)).make == "International"
        assert (await tm.get_by_truck_number("T-01")).pid == truck.pid
        assert await tm.get_by_truck_number("T-99") is None

    async def test_duplicate_truck_number(self, build):
        await build.truck(truck_number="T-01", license_plate="A")
        with pytest.raises(exp.PromethiumDuplicateError):
            await build.truck(truck_number="T-01", license_plate="B")

    async def test_duplicate_license_plate_is_a_database_conflict(self, build):
        await build.truck(truck_number="T-01", license_plate="SAME")
        with pytest.raises(exp.PromethiumDuplicateError):
            await build.truck(truck_number="T-02", license_plate="SAME")

    async def test_update_number_collision(self, db, build):
        a = await build.truck(truck_number="T-01")
        await build.truck(truck_number="T-02")
        tm = TruckManager(db)
        with pytest.raises(exp.PromethiumDuplicateError):
            await tm.update(a.pid, s.TruckUpdate(truck_number="T-02"))
        same = await tm.update(a.pid, s.TruckUpdate(truck_number="T-01", notes="ok"))
        assert same.notes == "ok"
        renamed = await tm.update(a.pid, s.TruckUpdate(truck_number="T-10"))
        assert renamed.truck_number == "T-10"

    async def test_get_active(self, db, build):
        b = await build.truck(truck_number="T-02")
        a = await build.truck(truck_number="T-01")
        await build.truck(truck_number="T-03", enabled=False)
        assert [t.pid for t in await TruckManager(db).get_active()] == [a.pid, b.pid]

    async def test_delete_clears_truck_on_orders(self, db, build):
        from datetime import date

        from promethium.managers import DeliveryOrderManager

        customer = await build.customer()
        tank = await build.tank(customer)
        driver = await build.driver()
        truck = await build.truck()
        order = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=date.today())
        tm = TruckManager(db)
        assert await tm.delete(truck.pid) is True
        assert (await DeliveryOrderManager(db).get_by_pid(order.pid)).truck_pid is None
        with pytest.raises(exp.PromethiumNotFoundError):
            await tm.delete(truck.pid)

    async def test_search(self, db, build):
        await build.truck(truck_number="T-01", make="International")
        await build.truck(truck_number="T-02", make="Kenworth")
        total, rows = await TruckManager(db).search(s.TruckSearchOptions(filters=[{"id": "make", "value": "ken"}]))
        assert total == 1 and rows[0].truck_number == "T-02"
