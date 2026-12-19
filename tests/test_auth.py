"""
Authentication and role authorization: password hashing, session tokens, the login
manager methods, and the HTTP endpoints with real cookies against the real app.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from promethium import cfg, schemas as s
from promethium import exceptions as exp
from promethium.auth import require
from promethium.database import crud as c
from promethium.managers import DeliveryOrderManager, InvoiceManager, UserManager
from promethium.security import create_access_token, decode_access_token, hash_password, verify_password

PASSWORD = "Promethium!test1"
COOKIE = "promethium_session"


async def login(client, email, password=PASSWORD):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp


def _key() -> str:
    return cfg.env.SECRET_KEY.get_secret_value()


class TestPasswordHashing:
    def test_hash_differs_from_plain_text_and_from_another_hash(self):
        first = hash_password(PASSWORD)
        assert first != PASSWORD
        assert first != hash_password(PASSWORD)

    def test_verify_right_and_wrong_password(self):
        hashed = hash_password(PASSWORD)
        assert verify_password(PASSWORD, hashed) is True
        assert verify_password("wrong-password", hashed) is False

    def test_verify_without_a_hash_is_false(self):
        assert verify_password("x", None) is False


class TestTokens:
    def test_round_trip(self):
        pid = uuid4()
        assert decode_access_token(create_access_token(pid)) == pid

    def test_tampered_signature_is_rejected(self):
        token = create_access_token(uuid4())
        head, sig = token.rsplit(".", 1)
        mid = len(sig) // 2
        flipped = "A" if sig[mid] != "A" else "B"
        with pytest.raises(exp.PromethiumAuthError):
            decode_access_token(f"{head}.{sig[:mid]}{flipped}{sig[mid + 1:]}")

    def test_expired_token_is_rejected(self):
        past = datetime.now(UTC) - timedelta(hours=1)
        token = jwt.encode({"sub": str(uuid4()), "iat": past, "exp": past}, _key(), algorithm="HS256")
        with pytest.raises(exp.PromethiumAuthError):
            decode_access_token(token)

    def test_token_signed_with_another_key_is_rejected(self):
        now = datetime.now(UTC)
        payload = {"sub": str(uuid4()), "iat": now, "exp": now + timedelta(hours=1)}
        token = jwt.encode(payload, "another-key-" * 4, algorithm="HS256")
        with pytest.raises(exp.PromethiumAuthError):
            decode_access_token(token)

    def test_subject_that_is_not_a_uuid_is_rejected(self):
        now = datetime.now(UTC)
        payload = {"sub": "not-a-uuid", "iat": now, "exp": now + timedelta(hours=1)}
        with pytest.raises(exp.PromethiumAuthError):
            decode_access_token(jwt.encode(payload, _key(), algorithm="HS256"))


class TestAuthenticateManager:
    async def test_success_sets_last_login_and_ignores_email_case(self, db, build):
        user = await build.user(password=PASSWORD)
        assert user.last_login_at is None
        got = await UserManager(db).authenticate(user.email.upper(), PASSWORD)
        assert got.pid == user.pid
        assert got.last_login_at is not None

    async def test_failures_share_one_message(self, db, build):
        user = await build.user(password=PASSWORD)
        disabled = await build.user(password=PASSWORD, enabled=False)
        um = UserManager(db)
        messages = []
        for email, password in (
            (user.email, "wrong-password"),
            ("nobody@promethium.local", PASSWORD),
            (disabled.email, PASSWORD),
        ):
            with pytest.raises(exp.PromethiumAuthError) as info:
                await um.authenticate(email, password)
            messages.append(str(info.value))
        assert len(set(messages)) == 1

    async def test_change_password_with_wrong_current_password(self, db, build):
        user = await build.user(password=PASSWORD)
        um = UserManager(db)
        with pytest.raises(exp.PromethiumInvalidError):
            await um.change_password(user.pid, "wrong-password", "NewPassword!2")
        assert (await um.authenticate(user.email, PASSWORD)).pid == user.pid

    async def test_change_password_replaces_the_old_one(self, db, build):
        user = await build.user(password=PASSWORD)
        um = UserManager(db)
        assert await um.change_password(user.pid, PASSWORD, "NewPassword!2") is True
        assert (await um.authenticate(user.email, "NewPassword!2")).pid == user.pid
        with pytest.raises(exp.PromethiumAuthError):
            await um.authenticate(user.email, PASSWORD)

    async def test_update_can_reset_the_password(self, db, build):
        user = await build.user(password=PASSWORD)
        um = UserManager(db)
        await um.update(user.pid, s.UserUpdate(password="ResetPassword!3"))
        assert (await um.authenticate(user.email, "ResetPassword!3")).pid == user.pid
        with pytest.raises(exp.PromethiumAuthError):
            await um.authenticate(user.email, PASSWORD)

    async def test_user_without_a_password_cannot_log_in(self, db, build):
        user = await build.user()
        with pytest.raises(exp.PromethiumAuthError):
            await UserManager(db).authenticate(user.email, PASSWORD)

    def test_short_password_fails_validation(self):
        with pytest.raises(ValueError):
            s.UserCreate(
                email="short@promethium.local",
                first_name="A",
                last_name="B",
                role=s.UserRoles.DISPATCHER,
                password="short",
            )


class TestLoginEndpoints:
    async def test_login_success_sets_cookie(self, client, build):
        user = await build.user(password=PASSWORD)
        resp = await login(client, user.email)
        data = resp.json()["data"]
        assert data["email"] == user.email
        assert "password_hash" not in data
        cookie = resp.headers["set-cookie"].lower()
        assert f"{COOKIE}=" in cookie
        for part in ("httponly", "path=/", "samesite=lax", f"max-age={cfg.env.ACCESS_TOKEN_TTL_MINUTES * 60}"):
            assert part in cookie

    async def test_failed_logins_are_401_with_the_same_message(self, client, build):
        user = await build.user(password=PASSWORD)
        disabled = await build.user(password=PASSWORD, enabled=False)
        bodies = []
        for email, password in (
            (user.email, "wrong-password"),
            ("nobody@promethium.local", PASSWORD),
            (disabled.email, PASSWORD),
        ):
            resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
            assert resp.status_code == 401
            bodies.append(resp.json()["message"])
        assert len(set(bodies)) == 1

    async def test_me_requires_the_cookie(self, client, build):
        user = await build.user(password=PASSWORD)
        assert (await client.get("/api/v1/auth/me")).status_code == 401
        await login(client, user.email)
        resp = await client.get("/api/v1/auth/me")
        assert resp.status_code == 200
        assert resp.json()["data"]["pid"] == str(user.pid)

    async def test_logout_expires_the_cookie(self, client, build):
        user = await build.user(password=PASSWORD)
        await login(client, user.email)
        resp = await client.post("/api/v1/auth/logout")
        assert resp.status_code == 200
        cookie = resp.headers["set-cookie"].lower()
        assert f"{COOKIE}=" in cookie
        assert "max-age=0" in cookie or "1970" in cookie
        client.cookies.clear()
        assert (await client.get("/api/v1/auth/me")).status_code == 401

    async def test_health_is_public(self, client):
        assert (await client.get("/api/v1/health")).status_code == 200

    async def test_protected_route_without_cookie_is_401(self, client):
        assert (await client.get("/api/v1/customers/customers")).status_code == 401

    async def test_garbage_cookie_is_401(self, client):
        client.cookies.set(COOKIE, "nonsense")
        assert (await client.get("/api/v1/customers/customers")).status_code == 401

    async def test_change_password_over_http(self, client, build):
        user = await build.user(password=PASSWORD)
        await login(client, user.email)
        url = "/api/v1/auth/change_password"
        bad = await client.post(url, json={"current_password": "wrong-password", "new_password": "NewPassword!2"})
        assert bad.status_code == 400
        good = await client.post(url, json={"current_password": PASSWORD, "new_password": "NewPassword!2"})
        assert good.status_code == 200
        client.cookies.clear()
        await login(client, user.email, "NewPassword!2")


class TestRoleGating:
    async def test_driver_is_blocked_and_dispatcher_allowed(self, client, build):
        driver = await build.driver(password=PASSWORD)
        dispatcher = await build.user(s.UserRoles.DISPATCHER, password=PASSWORD)
        paths = ("/api/v1/customers/customers", "/api/v1/trucks/trucks", "/api/v1/reports/deliveries")

        await login(client, driver.email)
        for path in paths:
            assert (await client.get(path)).status_code == 403, path

        client.cookies.clear()
        await login(client, dispatcher.email)
        for path in paths[:2]:
            assert (await client.get(path)).status_code == 200, path

    async def test_only_admin_creates_users(self, client, build):
        dispatcher = await build.user(s.UserRoles.DISPATCHER, password=PASSWORD)
        admin = await build.user(s.UserRoles.ADMIN, password=PASSWORD)
        body = {
            "email": "created@promethium.local",
            "first_name": "New",
            "last_name": "Person",
            "role": "DISPATCHER",
            "password": "CreatedPass!4",
        }
        await login(client, dispatcher.email)
        assert (await client.post("/api/v1/users/user", json=body)).status_code == 403

        client.cookies.clear()
        await login(client, admin.email)
        resp = await client.post("/api/v1/users/user", json=body)
        assert resp.status_code == 200, resp.text

        client.cookies.clear()
        await login(client, body["email"], body["password"])

    async def test_driver_user_access(self, client, build):
        driver = await build.driver(password=PASSWORD)
        other = await build.driver()
        await login(client, driver.email)
        assert (await client.get("/api/v1/users/users")).status_code == 403
        assert (await client.get("/api/v1/users/user", params={"pid": str(driver.pid)})).status_code == 200
        assert (await client.get("/api/v1/users/user", params={"pid": str(other.pid)})).status_code == 403
        assert (await client.get("/api/v1/users/drivers")).status_code == 200


ORDERS = "/api/v1/delivery-orders"


class TestRequireFactory:
    @pytest.mark.parametrize("name", ["nope", "can_record_delivery"])
    def test_unusable_policy_method_fails_at_import_time(self, name):
        with pytest.raises(ValueError):
            require(name)

    def test_argument_free_method_is_accepted(self):
        assert callable(require("can_manage_users"))


class TestSecretColumnsAreNotSearchable:
    async def test_password_hash_filter_and_sort_are_ignored(self, client, db, build):
        admin = await build.user(s.UserRoles.ADMIN, password=PASSWORD)
        await login(client, admin.email)
        url = "/api/v1/users/users"
        total = (await client.get(url)).json()["meta"]["total_row_count"]
        stored = (await c.users.get_credentials_by_pid(db, admin.pid)).password_hash
        filters = f'[{{"id": "password_hash", "value": "{stored[:20]}"}}]'
        filtered = await client.get(url, params={"filters": filters})
        assert filtered.status_code == 200, filtered.text
        assert filtered.json()["meta"]["total_row_count"] == total
        sorted_ = await client.get(url, params={"sorting": '[{"id": "password_hash", "desc": false}]'})
        assert sorted_.status_code == 200, sorted_.text


class TestDriverOrders:
    @pytest.fixture
    async def setup(self, db, build):
        customer = await build.customer()
        tank = await build.tank(customer)
        truck = await build.truck()
        driver_a = await build.driver(password=PASSWORD)
        driver_b = await build.driver(password=PASSWORD)
        dm = DeliveryOrderManager(db)
        orders = []
        for driver in (driver_a, driver_b):
            order = await build.order(customer, tank, driver=driver, truck=truck, scheduled_on=date.today())
            await dm.dispatch(order.pid)
            orders.append(order)
        return driver_a, driver_b, orders[0], orders[1], customer, tank

    async def test_driver_completes_only_own_order(self, client, db, setup):
        a, _, order1, order2, _, _ = setup
        await login(client, a.email)
        body = {"delivered_gallons": "150.00"}
        ok = await client.post(f"{ORDERS}/delivery-order/complete", params={"pid": str(order1.pid)}, json=body)
        assert ok.status_code == 200, ok.text
        assert ok.json()["data"]["status"] == "DELIVERED"

        denied = await client.post(f"{ORDERS}/delivery-order/complete", params={"pid": str(order2.pid)}, json=body)
        assert denied.status_code == 403
        assert (await DeliveryOrderManager(db).get_by_pid(order2.pid)).status == s.OrderStatuses.DISPATCHED

    async def test_driver_cannot_suppress_the_invoice(self, client, db, setup):
        a, _, order1, _, _, _ = setup
        await login(client, a.email)
        body = {"delivered_gallons": "150.00", "create_invoice": False}
        resp = await client.post(f"{ORDERS}/delivery-order/complete", params={"pid": str(order1.pid)}, json=body)
        assert resp.status_code == 200, resp.text
        assert await InvoiceManager(db).get_by_order(order1.pid) is not None

    async def test_dispatcher_may_skip_the_invoice(self, client, db, build, setup):
        _, _, _, order2, _, _ = setup
        dispatcher = await build.user(s.UserRoles.DISPATCHER, password=PASSWORD)
        await login(client, dispatcher.email)
        body = {"delivered_gallons": "150.00", "create_invoice": False}
        resp = await client.post(f"{ORDERS}/delivery-order/complete", params={"pid": str(order2.pid)}, json=body)
        assert resp.status_code == 200, resp.text
        assert await InvoiceManager(db).get_by_order(order2.pid) is None

    async def test_driver_list_is_limited_to_own_orders(self, client, setup):
        a, _, order1, _, _, _ = setup
        await login(client, a.email)
        resp = await client.get(f"{ORDERS}/delivery-orders")
        assert resp.status_code == 200
        body = resp.json()
        assert [o["pid"] for o in body["data"]] == [str(order1.pid)]
        assert body["meta"]["total_row_count"] == 1

    async def test_driver_cannot_query_another_driver(self, client, setup):
        a, b, _, _, _, _ = setup
        await login(client, a.email)
        url = f"{ORDERS}/delivery-orders/by_driver"
        assert (await client.get(url, params={"driver_pid": str(b.pid)})).status_code == 403
        assert (await client.get(url, params={"driver_pid": str(a.pid)})).status_code == 200

    async def test_driver_cannot_read_or_change_other_orders(self, client, setup):
        a, _, order1, order2, customer, tank = setup
        await login(client, a.email)
        assert (await client.get(f"{ORDERS}/delivery-order", params={"pid": str(order2.pid)})).status_code == 403
        assert (await client.get(f"{ORDERS}/delivery-order", params={"pid": str(order1.pid)})).status_code == 200
        create = {
            "order_type": "WILL_CALL",
            "customer_pid": str(customer.pid),
            "tank_pid": str(tank.pid),
            "requested_gallons": "150.00",
            "price_per_gallon": "4.389",
        }
        assert (await client.post(f"{ORDERS}/delivery-order", json=create)).status_code == 403
        dispatch = await client.post(f"{ORDERS}/delivery-order/dispatch", params={"pid": str(order1.pid)})
        assert dispatch.status_code == 403

    async def test_dispatcher_sees_all_and_completes_any(self, client, build, setup):
        _, _, order1, order2, _, _ = setup
        dispatcher = await build.user(s.UserRoles.DISPATCHER, password=PASSWORD)
        await login(client, dispatcher.email)
        resp = await client.get(f"{ORDERS}/delivery-orders")
        assert {o["pid"] for o in resp.json()["data"]} == {str(order1.pid), str(order2.pid)}
        done = await client.post(
            f"{ORDERS}/delivery-order/complete",
            params={"pid": str(order2.pid)},
            json={"delivered_gallons": "150.00"},
        )
        assert done.status_code == 200, done.text


class TestActingUserIsRecorded:
    async def test_order_creator_comes_from_the_session(self, client, build):
        dispatcher = await build.user(s.UserRoles.DISPATCHER, password=PASSWORD)
        customer = await build.customer()
        tank = await build.tank(customer)
        await login(client, dispatcher.email)
        resp = await client.post(
            f"{ORDERS}/delivery-order",
            json={
                "order_type": "WILL_CALL",
                "customer_pid": str(customer.pid),
                "tank_pid": str(tank.pid),
                "requested_gallons": "150.00",
                "price_per_gallon": "4.389",
            },
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["created_by_pid"] == str(dispatcher.pid)

    async def test_payment_recorder_comes_from_the_session(self, client, build):
        dispatcher = await build.user(s.UserRoles.DISPATCHER, password=PASSWORD)
        customer = await build.customer()
        invoice = await build.invoice(customer, subtotal="100.00")
        await login(client, dispatcher.email)
        resp = await client.post(
            "/api/v1/payments/payment",
            json={"invoice_pid": str(invoice.pid), "amount": "50.00", "method": "CHECK"},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["recorded_by_pid"] == str(dispatcher.pid)

    async def test_recorded_by_in_the_body_is_ignored(self, client, build):
        dispatcher = await build.user(s.UserRoles.DISPATCHER, password=PASSWORD)
        customer = await build.customer()
        invoice = await build.invoice(customer, subtotal="100.00")
        await login(client, dispatcher.email)
        resp = await client.post(
            "/api/v1/payments/payment",
            json={
                "invoice_pid": str(invoice.pid),
                "amount": "50.00",
                "method": "CHECK",
                "recorded_by_pid": str(uuid4()),
            },
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["recorded_by_pid"] == str(dispatcher.pid)
