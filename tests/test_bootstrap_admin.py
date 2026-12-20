"""The bootstrap_admin command, driven against the test database."""

import contextlib

import pytest

from promethium import exceptions as exp, schemas as s
from promethium.commands import bootstrap_admin as ba
from promethium.managers import UserManager

PASSWORD = "BootStrap!2026"
EMAIL = "root@example.com"


@pytest.fixture
def factory(db):
    @contextlib.asynccontextmanager
    async def session_factory():
        yield db

    return session_factory


@pytest.fixture
def env_password(monkeypatch):
    monkeypatch.setenv("PM_ENV_BOOTSTRAP_PASSWORD", PASSWORD)


class TestBootstrapAdmin:
    async def test_creates_admin(self, db, factory, env_password):
        rc = await ba.amain(["--email", EMAIL], session_factory=factory)
        assert rc == 0
        user = await UserManager(db).get_by_email(EMAIL)
        assert user.role == s.UserRoles.ADMIN
        assert user.enabled is True
        assert (user.first_name, user.last_name) == ("Admin", "User")
        await UserManager(db).authenticate(EMAIL, PASSWORD)

    async def test_updates_existing_user(self, db, factory, env_password):
        um = UserManager(db)
        await um.create(
            s.UserCreate(
                email=EMAIL,
                first_name="Dee",
                last_name="Spatcher",
                role=s.UserRoles.DISPATCHER,
                enabled=False,
                password="OldPassw0rd!",
            )
        )
        rc = await ba.amain(["--email", EMAIL], session_factory=factory)
        assert rc == 0
        user = await um.get_by_email(EMAIL)
        assert user.role == s.UserRoles.DISPATCHER
        assert user.enabled is True
        assert (user.first_name, user.last_name) == ("Dee", "Spatcher")
        await um.authenticate(EMAIL, PASSWORD)
        with pytest.raises(exp.PromethiumAuthError):
            await um.authenticate(EMAIL, "OldPassw0rd!")

    async def test_prompt_path(self, db, factory, monkeypatch):
        monkeypatch.delenv("PM_ENV_BOOTSTRAP_PASSWORD", raising=False)
        monkeypatch.setattr(ba.getpass, "getpass", lambda prompt="": PASSWORD)
        assert await ba.amain(["--email", EMAIL], session_factory=factory) == 0
        await UserManager(db).authenticate(EMAIL, PASSWORD)

    async def test_prompt_mismatch(self, db, factory, monkeypatch):
        monkeypatch.delenv("PM_ENV_BOOTSTRAP_PASSWORD", raising=False)
        answers = iter([PASSWORD, "Different!2026"])
        monkeypatch.setattr(ba.getpass, "getpass", lambda prompt="": next(answers))
        assert await ba.amain(["--email", EMAIL], session_factory=factory) == 2
        assert await UserManager(db).get_by_email(EMAIL) is None

    async def test_too_short_password(self, db, factory, monkeypatch):
        monkeypatch.setenv("PM_ENV_BOOTSTRAP_PASSWORD", "short")
        assert await ba.amain(["--email", EMAIL], session_factory=factory) == 2
        assert await UserManager(db).get_by_email(EMAIL) is None

    async def test_function_reports_created_then_updated(self, db):
        args = (db, EMAIL, PASSWORD, "Admin", "User")
        assert await ba.bootstrap_admin(*args) == "created"
        assert await ba.bootstrap_admin(*args) == "updated"
