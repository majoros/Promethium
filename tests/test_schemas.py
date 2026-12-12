"""Pydantic contracts: search option parsing, field constraints, response envelope."""

import json
from datetime import UTC, date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from promethium import exceptions as exp, schemas as s


class TestSearchOptions:
    def test_defaults(self):
        opts = s.SearchOptions()
        assert opts.start == 0
        assert opts.size == 10
        assert opts.sorting == []
        assert opts.filters == []
        assert opts.global_filter is None
        assert opts.limit_by_enabled is False

    def test_sorting_and_filters_from_json_strings(self):
        opts = s.SearchOptions(
            sorting='[{"id": "last_name", "desc": true}]',
            filters='[{"id": "town", "value": "Millbrook"}]',
        )
        assert opts.sorting == [s.SearchSorting(id="last_name", desc=True)]
        assert opts.filters == [s.SearchFilter(id="town", value="Millbrook")]

    def test_top_level_object_string_is_not_a_list(self):
        # Only a JSON list is accepted at the top level; a bare object yields no filters.
        opts = s.SearchOptions(filters='{"id": "status", "value": "PENDING"}')
        assert opts.filters == []

    def test_list_of_json_strings(self):
        opts = s.SearchOptions(filters=['{"id": "a", "value": "1"}', '{"id": "b", "value": "2"}'])
        assert [f.id for f in opts.filters] == ["a", "b"]

    def test_dicts_and_instances_are_accepted(self):
        opts = s.SearchOptions(
            sorting=[{"id": "town", "desc": False}, s.SearchSorting(id="state", desc=True)],
        )
        assert [x.id for x in opts.sorting] == ["town", "state"]

    def test_non_list_values_become_empty(self):
        assert s.SearchOptions(sorting="{}").sorting == []
        assert s.SearchOptions(filters=42).filters == []

    def test_malformed_json_raises_promethium_value_error(self):
        with pytest.raises(exp.PromethiumValueError):
            s.SearchOptions(filters="[not json")

    def test_date_range_filter_value(self):
        opts = s.SearchOptions(filters=[{"id": "scheduled_on", "value": ["2026-12-01", None]}])
        assert opts.filters[0].value == ["2026-12-01", None]

    def test_global_filter_alias(self):
        assert s.SearchOptions(globalFilter="oil").global_filter == "oil"
        assert s.SearchOptions(global_filter="oil").global_filter == "oil"
        dumped = s.SearchOptions(globalFilter="oil").model_dump(by_alias=True)
        assert dumped["globalFilter"] == "oil"

    def test_entity_search_options_inherit(self):
        assert issubclass(s.CustomerSearchOptions, s.SearchOptions)
        assert issubclass(s.DeliveryOrderSearchOptions, s.SearchOptions)
        assert issubclass(s.InvoiceSearchOptions, s.SearchOptions)


class TestResponseEnvelope:
    def test_defaults(self):
        resp = s.PromethiumResponse[int](data=5)
        assert resp.status == "SUCCESS" or resp.status.upper() == "SUCCESS"
        assert resp.data == 5
        assert resp.errors is None or resp.errors == []
        assert resp.meta.timestamp.tzinfo is not None

    def test_meta_total_row_count(self):
        resp = s.PromethiumResponse[list](data=[], meta=s.ResponseMeta(total_row_count=7))
        assert resp.meta.total_row_count == 7

    def test_serialises_nested_models(self):
        truck = s.Truck(pid=uuid4(), truck_number="T-01", capacity_gallons=Decimal("2800.00"))
        body = json.loads(s.PromethiumResponse[s.Truck](data=truck).model_dump_json())
        assert body["data"]["truck_number"] == "T-01"
        assert body["data"]["capacity_gallons"] == "2800.00"


class TestFieldConstraints:
    def order_payload(self, **overrides):
        data = {
            "customer_pid": uuid4(),
            "tank_pid": uuid4(),
            "requested_gallons": Decimal("150.00"),
            "price_per_gallon": Decimal("4.389"),
        }
        data.update(overrides)
        return data

    def test_order_requested_gallons_must_be_positive(self):
        with pytest.raises(ValidationError):
            s.DeliveryOrderCreate(**self.order_payload(requested_gallons=Decimal("0")))

    def test_order_price_decimal_places(self):
        with pytest.raises(ValidationError):
            s.DeliveryOrderCreate(**self.order_payload(price_per_gallon=Decimal("4.3891")))
        assert s.DeliveryOrderCreate(**self.order_payload()).order_type == s.OrderTypes.WILL_CALL

    def test_order_price_cannot_be_negative(self):
        with pytest.raises(ValidationError):
            s.DeliveryOrderCreate(**self.order_payload(price_per_gallon=Decimal("-1")))

    def test_order_complete_requires_positive_gallons(self):
        with pytest.raises(ValidationError):
            s.DeliveryOrderComplete(delivered_gallons=Decimal("0"))
        assert s.DeliveryOrderComplete(delivered_gallons=Decimal("10")).create_invoice is True

    def test_order_type_and_status_enums(self):
        assert {t.value for t in s.OrderTypes} == {"AUTOMATIC", "WILL_CALL", "EMERGENCY"}
        assert {t.value for t in s.OrderStatuses} == {"PENDING", "SCHEDULED", "DISPATCHED", "DELIVERED", "CANCELLED"}
        with pytest.raises(ValidationError):
            s.DeliveryOrderCreate(**self.order_payload(order_type="RUSH"))

    def test_tank_state_is_two_letters(self):
        base = dict(customer_pid=uuid4(), label="Main", street_address="1 Main", town="X", postal_code="12345")
        with pytest.raises(ValidationError):
            s.TankCreate(state="New York", **base)
        tank = s.TankCreate(state="NY", **base)
        assert tank.capacity_gallons == Decimal("275.00")
        assert tank.enabled is True

    def test_tank_capacity_must_be_positive(self):
        with pytest.raises(ValidationError):
            s.TankCreate(
                customer_pid=uuid4(), label="Main", street_address="1 Main", town="X", state="NY",
                postal_code="12345", capacity_gallons=Decimal("0"),
            )

    def test_customer_payment_terms_range(self):
        base = dict(first_name="A", last_name="B", street_address="1", town="T", state="NY", postal_code="1")
        with pytest.raises(ValidationError):
            s.CustomerCreate(payment_terms_days=121, **base)
        with pytest.raises(ValidationError):
            s.CustomerCreate(payment_terms_days=-1, **base)
        customer = s.CustomerCreate(**base)
        assert customer.customer_type == s.CustomerTypes.RESIDENTIAL
        assert customer.purchase_order_required is False

    def test_payment_amount_must_be_positive(self):
        with pytest.raises(ValidationError):
            s.PaymentCreate(invoice_pid=uuid4(), amount=Decimal("0"), method=s.PaymentMethods.CHECK)
        with pytest.raises(ValidationError):
            s.PaymentCreate(invoice_pid=uuid4(), amount=Decimal("1.005"), method=s.PaymentMethods.CHECK)

    def test_invoice_amounts_cannot_be_negative(self):
        with pytest.raises(ValidationError):
            s.InvoiceCreate(customer_pid=uuid4(), subtotal=Decimal("-1"))
        inv = s.InvoiceCreate(customer_pid=uuid4(), subtotal=Decimal("10.00"))
        assert inv.tax == Decimal("0.00")

    def test_truck_model_year_range(self):
        with pytest.raises(ValidationError):
            s.TruckCreate(truck_number="T", capacity_gallons=Decimal("1"), model_year=1979)
        with pytest.raises(ValidationError):
            s.TruckCreate(truck_number="T", capacity_gallons=Decimal("0"))

    def test_user_defaults(self):
        user = s.UserCreate(email="A@B.com", first_name="A", last_name="B")
        assert user.role == s.UserRoles.DISPATCHER
        assert user.enabled is True

    def test_update_schemas_are_fully_optional(self):
        for cls in (s.UserUpdate, s.CustomerUpdate, s.TankUpdate, s.TruckUpdate, s.DeliveryOrderUpdate,
                    s.InvoiceUpdate, s.PaymentUpdate):
            assert cls().model_dump(exclude_unset=True) == {}

    def test_read_schemas_accept_orm_style_objects(self):
        class Row:
            pid = uuid4()
            truck_number = "T-09"
            license_plate = None
            make = None
            model = None
            model_year = None
            capacity_gallons = Decimal("1500.00")
            enabled = True
            notes = None
            created_at = None
            updated_at = None

        truck = s.Truck.model_validate(Row(), from_attributes=True)
        assert truck.truck_number == "T-09"


class TestReportSchemas:
    def test_report_base_timestamps_are_utc(self):
        report = s.ReceivablesReport(as_of=date.today())
        assert report.generated_at.tzinfo is UTC
        assert report.aging.current == Decimal("0.00")
        assert report.rows == []

    def test_delivery_totals_are_shared(self):
        assert issubclass(s.DeliveriesReport, s.DeliveryTotals)
        assert issubclass(s.DeliveryPeriodRow, s.DeliveryTotals)
        assert issubclass(s.DriverActivityRow, s.DeliveryTotals)
        assert issubclass(s.DeliveriesReport, s.DateRangeReport)
        assert issubclass(s.DateRangeReport, s.ReportBase)

    def test_report_periods(self):
        assert {p.value for p in s.ReportPeriods} == {"DAY", "WEEK", "MONTH"}
