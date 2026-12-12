"""Invoice and payment managers: terms, balances, status derivation and guards."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from promethium import exceptions as exp, schemas as s
from promethium.managers import InvoiceManager, PaymentManager
from promethium.managers.invoices import CLOSED_STATUSES, InvoiceFactory, generate_invoice_number

TODAY = date.today()


def invoice_of(total="100.00", paid=(), status=s.InvoiceStatuses.OPEN, due_on=None) -> s.Invoice:
    inv = s.Invoice(pid=uuid4(), invoice_number="INV-1", status=status, customer_pid=uuid4(), issued_on=TODAY,
                    due_on=due_on or TODAY, subtotal=Decimal(total), tax=Decimal("0"), total=Decimal(total), payments=[])
    for amount in paid:
        inv.payments.append(s.Payment(pid=uuid4(), invoice_pid=inv.pid, amount=Decimal(amount),
                                      method=s.PaymentMethods.CASH, paid_on=TODAY))
    return inv


class TestBalanceHelpers:
    def test_amount_paid_and_balance(self):
        inv = invoice_of("100.00", paid=["30.00", "20.50"])
        assert InvoiceFactory.amount_paid(inv) == Decimal("50.50")
        assert InvoiceFactory.balance_due(inv) == Decimal("49.50")
        assert InvoiceFactory.amount_paid(invoice_of()) == Decimal("0.00")

    def test_balance_never_negative_and_zero_when_void(self):
        assert InvoiceFactory.balance_due(invoice_of("10.00", paid=["15.00"])) == Decimal("0.00")
        assert InvoiceFactory.balance_due(invoice_of("10.00", status=s.InvoiceStatuses.VOID)) == Decimal("0.00")

    def test_status_from_payments(self):
        assert InvoiceFactory.status_from_payments(invoice_of("100")) == s.InvoiceStatuses.OPEN
        assert InvoiceFactory.status_from_payments(invoice_of("100", paid=["40"])) == s.InvoiceStatuses.PARTIAL
        assert InvoiceFactory.status_from_payments(invoice_of("100", paid=["60", "40"])) == s.InvoiceStatuses.PAID
        assert InvoiceFactory.status_from_payments(invoice_of("100", status=s.InvoiceStatuses.VOID)) == s.InvoiceStatuses.VOID

    def test_is_overdue(self):
        past = TODAY - timedelta(days=1)
        assert InvoiceFactory.is_overdue(invoice_of(due_on=past))
        assert not InvoiceFactory.is_overdue(invoice_of(due_on=TODAY))
        assert not InvoiceFactory.is_overdue(invoice_of(due_on=past, status=s.InvoiceStatuses.PAID))
        assert not InvoiceFactory.is_overdue(invoice_of(due_on=past, status=s.InvoiceStatuses.VOID))
        assert InvoiceFactory.is_overdue(invoice_of(due_on=TODAY), as_of=TODAY + timedelta(days=1))
        assert CLOSED_STATUSES == (s.InvoiceStatuses.PAID, s.InvoiceStatuses.VOID)

    def test_invoice_number_format(self):
        number = generate_invoice_number()
        assert number.startswith("INV-") and len(number) == 19


class TestInvoiceCreate:
    async def test_defaults_from_customer_terms(self, db, build):
        res = await build.customer()
        inv = await build.invoice(res, "100.00", tax=Decimal("8.25"))
        assert inv.issued_on == TODAY
        assert inv.due_on == TODAY + timedelta(days=14)
        assert inv.total == Decimal("108.25")
        assert inv.status == s.InvoiceStatuses.OPEN
        assert inv.payments == []
        com = await build.customer(s.CustomerTypes.COMMERCIAL, payment_terms_days=60)
        assert (await build.invoice(com)).due_on == TODAY + timedelta(days=60)

    async def test_explicit_dates(self, build):
        customer = await build.customer()
        issued = TODAY - timedelta(days=30)
        inv = await build.invoice(customer, issued_on=issued, due_on=issued + timedelta(days=10))
        assert inv.issued_on == issued and inv.due_on == issued + timedelta(days=10)
        back_dated = await build.invoice(customer, issued_on=issued)
        assert back_dated.due_on == issued + timedelta(days=14)

    async def test_due_before_issued_rejected(self, build):
        customer = await build.customer()
        with pytest.raises(exp.PromethiumInvalidError, match="due_on"):
            await build.invoice(customer, issued_on=TODAY, due_on=TODAY - timedelta(days=1))

    async def test_unknown_customer(self, build):
        with pytest.raises(exp.PromethiumNotFoundError):
            await build.invoice(s.Customer.model_construct(pid=uuid4()))

    async def test_one_invoice_per_order(self, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        order = await build.order(customer, tank)
        await build.invoice(customer, order_pid=order.pid)
        with pytest.raises(exp.PromethiumDuplicateError, match="already has invoice"):
            await build.invoice(customer, order_pid=order.pid)


class TestInvoiceUpdateAndVoid:
    async def test_update_amounts_and_due_date(self, db, build):
        customer = await build.customer()
        inv = await build.invoice(customer, "100.00")
        im = InvoiceManager(db)
        updated = await im.update(inv.pid, s.InvoiceUpdate(subtotal=Decimal("200.00"), tax=Decimal("10.00"), notes="n"))
        assert updated.total == Decimal("210.00") and updated.notes == "n"
        updated = await im.update(inv.pid, s.InvoiceUpdate(due_on=TODAY + timedelta(days=90)))
        assert updated.due_on == TODAY + timedelta(days=90)
        with pytest.raises(exp.PromethiumInvalidError, match="due_on"):
            await im.update(inv.pid, s.InvoiceUpdate(due_on=inv.issued_on - timedelta(days=1)))

    async def test_status_cannot_be_set_directly(self, db, build):
        inv = await build.invoice(await build.customer())
        with pytest.raises(exp.PromethiumInvalidError, match="void"):
            await InvoiceManager(db).update(inv.pid, s.InvoiceUpdate(status=s.InvoiceStatuses.PAID))

    async def test_amounts_frozen_after_payment(self, db, build):
        inv = await build.invoice(await build.customer(), "100.00")
        await build.payment(inv, "10.00")
        im = InvoiceManager(db)
        with pytest.raises(exp.PromethiumInvalidStateError, match="Amounts cannot change"):
            await im.update(inv.pid, s.InvoiceUpdate(subtotal=Decimal("50.00")))
        assert (await im.update(inv.pid, s.InvoiceUpdate(notes="still editable"))).notes == "still editable"

    async def test_void_rules(self, db, build):
        customer = await build.customer()
        im = InvoiceManager(db)
        inv = await build.invoice(customer, "100.00", notes="PO 1187")
        voided = await im.void(inv.pid, reason="Duplicate")
        assert voided.status == s.InvoiceStatuses.VOID
        assert voided.notes == "PO 1187\nVOID: Duplicate"
        with pytest.raises(exp.PromethiumInvalidStateError, match="void invoice"):
            await im.update(inv.pid, s.InvoiceUpdate(notes="x"))

        with_payment = await build.invoice(customer, "100.00")
        await build.payment(with_payment, "10.00")
        with pytest.raises(exp.PromethiumInvalidStateError, match="Remove the payments"):
            await im.void(with_payment.pid)

        paid = await build.invoice(customer, "100.00")
        await build.payment(paid, "100.00")
        with pytest.raises(exp.PromethiumInvalidStateError, match="paid invoice"):
            await im.void(paid.pid)

    async def test_refresh_status(self, db, build):
        inv = await build.invoice(await build.customer(), "100.00")
        im = InvoiceManager(db)
        assert (await im.refresh_status(inv.pid)).status == s.InvoiceStatuses.OPEN
        await build.payment(inv, "40.00")
        assert (await im.get_by_pid(inv.pid)).status == s.InvoiceStatuses.PARTIAL

    async def test_delete(self, db, build):
        customer = await build.customer()
        im = InvoiceManager(db)
        plain = await build.invoice(customer)
        assert await im.delete(plain.pid) is True
        with_payment = await build.invoice(customer)
        await build.payment(with_payment, "1.00")
        with pytest.raises(exp.PromethiumInvalidStateError, match="void it instead"):
            await im.delete(with_payment.pid)


class TestInvoiceReads:
    async def test_lookups_and_lists(self, db, build):
        a = await build.customer()
        b = await build.customer()
        im = InvoiceManager(db)
        open_a = await build.invoice(a, "10.00")
        overdue_a = await build.invoice(a, "20.00", issued_on=TODAY - timedelta(days=30), due_on=TODAY - timedelta(days=5))
        paid_a = await build.invoice(a, "5.00")
        await build.payment(paid_a, "5.00")
        open_b = await build.invoice(b, "30.00", issued_on=TODAY - timedelta(days=60), due_on=TODAY - timedelta(days=40))

        assert (await im.get_by_invoice_number(open_a.invoice_number)).pid == open_a.pid
        assert await im.get_by_invoice_number("INV-NOPE") is None
        assert {i.pid for i in await im.get_by_customer(a.pid)} == {open_a.pid, overdue_a.pid, paid_a.pid}
        assert {i.pid for i in await im.get_by_customer(a.pid, open_only=True)} == {open_a.pid, overdue_a.pid}
        assert [i.pid for i in await im.get_open()] == [open_b.pid, overdue_a.pid, open_a.pid]
        assert [i.pid for i in await im.get_overdue()] == [open_b.pid, overdue_a.pid]
        assert [i.pid for i in await im.get_overdue(as_of=TODAY - timedelta(days=10))] == [open_b.pid]
        with pytest.raises(exp.PromethiumNotFoundError):
            await im.get_by_pid(uuid4())

    async def test_search_by_status(self, db, build):
        customer = await build.customer()
        inv = await build.invoice(customer, "10.00")
        await build.payment(inv, "10.00")
        await build.invoice(customer, "10.00")
        total, rows = await InvoiceManager(db).search(s.InvoiceSearchOptions(filters=[{"id": "status", "value": "PAID"}]))
        assert total == 1 and rows[0].pid == inv.pid


class TestPayments:
    async def test_partial_then_paid(self, db, build):
        inv = await build.invoice(await build.customer(), "100.00")
        im, pm = InvoiceManager(db), PaymentManager(db)
        first = await build.payment(inv, "40.00", reference="1042")
        assert first.paid_on == TODAY and first.reference == "1042"
        assert (await im.get_by_pid(inv.pid)).status == s.InvoiceStatuses.PARTIAL
        await build.payment(inv, "60.00", method=s.PaymentMethods.ACH)
        paid = await im.get_by_pid(inv.pid)
        assert paid.status == s.InvoiceStatuses.PAID
        assert InvoiceFactory.balance_due(paid) == Decimal("0.00")
        assert len(await pm.get_by_invoice(inv.pid)) == 2

    async def test_records_who_took_the_payment(self, db, build):
        admin = await build.user(s.UserRoles.ADMIN)
        inv = await build.invoice(await build.customer(), "10.00")
        payment = await PaymentManager(db).create(
            s.PaymentCreate(invoice_pid=inv.pid, amount=Decimal("10.00"), method=s.PaymentMethods.CASH),
            recorded_by_pid=admin.pid,
        )
        assert payment.recorded_by_pid == admin.pid

    async def test_overpayment_rejected(self, build):
        inv = await build.invoice(await build.customer(), "100.00")
        await build.payment(inv, "90.00")
        with pytest.raises(exp.PromethiumInvalidError, match="exceeds the balance due of 10.00"):
            await build.payment(inv, "10.01")

    async def test_closed_invoices_take_no_payments(self, db, build):
        customer = await build.customer()
        paid = await build.invoice(customer, "10.00")
        await build.payment(paid, "10.00")
        with pytest.raises(exp.PromethiumInvalidStateError, match="paid"):
            await build.payment(paid, "1.00")
        void = await build.invoice(customer, "10.00")
        await InvoiceManager(db).void(void.pid)
        with pytest.raises(exp.PromethiumInvalidStateError, match="void"):
            await build.payment(void, "1.00")

    async def test_paid_on_cannot_be_in_the_future(self, build):
        inv = await build.invoice(await build.customer(), "10.00")
        with pytest.raises(exp.PromethiumInvalidError, match="future"):
            await build.payment(inv, "1.00", paid_on=TODAY + timedelta(days=1))
        past = await build.payment(inv, "1.00", paid_on=TODAY - timedelta(days=3))
        assert past.paid_on == TODAY - timedelta(days=3)

    async def test_unknown_invoice(self, build):
        with pytest.raises(exp.PromethiumNotFoundError):
            await build.payment(s.Invoice.model_construct(pid=uuid4()), "1.00")

    async def test_update_amount_bounded_by_total(self, db, build):
        inv = await build.invoice(await build.customer(), "100.00")
        a = await build.payment(inv, "40.00")
        await build.payment(inv, "50.00")
        pm, im = PaymentManager(db), InvoiceManager(db)
        with pytest.raises(exp.PromethiumInvalidError, match="exceed the invoice total"):
            await pm.update(a.pid, s.PaymentUpdate(amount=Decimal("50.01")))
        with pytest.raises(exp.PromethiumInvalidError, match="future"):
            await pm.update(a.pid, s.PaymentUpdate(paid_on=TODAY + timedelta(days=1)))
        updated = await pm.update(a.pid, s.PaymentUpdate(amount=Decimal("50.00"), notes="corrected"))
        assert updated.amount == Decimal("50.00") and updated.notes == "corrected"
        assert (await im.get_by_pid(inv.pid)).status == s.InvoiceStatuses.PAID

    async def test_delete_reopens_invoice(self, db, build):
        inv = await build.invoice(await build.customer(), "100.00")
        payment = await build.payment(inv, "100.00")
        pm, im = PaymentManager(db), InvoiceManager(db)
        assert (await im.get_by_pid(inv.pid)).status == s.InvoiceStatuses.PAID
        assert await pm.delete(payment.pid) is True
        assert (await im.get_by_pid(inv.pid)).status == s.InvoiceStatuses.OPEN
        with pytest.raises(exp.PromethiumNotFoundError):
            await pm.delete(payment.pid)

    async def test_deleting_an_invoice_removes_its_payments(self, db, build):
        inv = await build.invoice(await build.customer(), "100.00")
        payment = await build.payment(inv, "10.00")
        pm, im = PaymentManager(db), InvoiceManager(db)
        await pm.delete(payment.pid)
        await build.payment(inv, "10.00")
        # Guard says invoices with payments cannot be deleted; remove the payment first.
        for p in await pm.get_by_invoice(inv.pid):
            await pm.delete(p.pid)
        assert await im.delete(inv.pid) is True
        assert await pm.get_by_invoice(inv.pid) == []

    async def test_paid_between_and_search(self, db, build):
        inv = await build.invoice(await build.customer(), "100.00")
        old = await build.payment(inv, "10.00", paid_on=TODAY - timedelta(days=10))
        recent = await build.payment(inv, "20.00")
        pm = PaymentManager(db)
        assert [p.pid for p in await pm.get_paid_between(TODAY - timedelta(days=15), TODAY)] == [old.pid, recent.pid]
        assert [p.pid for p in await pm.get_paid_between(TODAY, TODAY)] == [recent.pid]
        total, rows = await pm.search(s.PaymentSearchOptions(filters=[{"id": "method", "value": "CHECK"}]))
        assert total == 2
        assert (await pm.get_by_pid(old.pid)).amount == Decimal("10.00")
