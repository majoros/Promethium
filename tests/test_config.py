"""Configuration schemas, secret handling and small helpers."""

import uuid

import pytest
from pydantic import BaseModel, SecretStr

from promethium import cfg, exceptions as exp, utils
from promethium.configs.schemas.database import ConfigDatabase
from promethium.configs.schemas.env import ConfigEnvironment
from promethium.configs.utils import CustomSecret
from promethium.constants import EnvironmentTypes
from promethium.database import models as m
from promethium.database.engine import camel_to_snake


class Holder(BaseModel):
    secret: CustomSecret


class TestCustomSecret:
    def test_str_and_repr_are_redacted(self):
        secret = CustomSecret("hunter2")
        assert str(secret) == "**********"
        assert "hunter2" not in repr(secret)
        assert secret.get_secret_value() == "hunter2"

    def test_custom_safe_value(self):
        secret = CustomSecret("real", "shown")
        assert str(secret) == "shown"

    def test_pydantic_coerces_str(self):
        holder = Holder(secret="hunter2")
        assert isinstance(holder.secret, CustomSecret)
        assert holder.secret.get_secret_value() == "hunter2"

    def test_pydantic_passes_through_instance(self):
        secret = CustomSecret("a", "b")
        assert Holder(secret=secret).secret is secret

    def test_pydantic_rejects_other_types(self):
        with pytest.raises(exp.PromethiumValueError):
            Holder(secret=123)

    def test_serialization_is_redacted(self):
        holder = Holder(secret="hunter2")
        assert holder.model_dump() == {"secret": "**********"}
        assert "hunter2" not in holder.model_dump_json()

    def test_json_schema_is_password_string(self):
        schema = Holder.model_json_schema()["properties"]["secret"]
        assert schema["type"] == "string"
        assert schema["format"] == "password"


class TestConfigDatabase:
    def test_defaults(self):
        db = ConfigDatabase()
        assert db.SQL_HOST == "localhost"
        assert db.SQL_PORT == 5432
        assert db.SQL_DATABASE == "promethium"
        assert db.SQL_POOL_RECYCLE == 300

    def test_uris_hide_the_password(self):
        db = ConfigDatabase(SQL_HOST="dbhost", SQL_PORT=5433, SQL_USER="u", SQL_PASSWORD=SecretStr("pw"), SQL_DATABASE="d")
        assert str(db.SQL_URI) == "postgresql+asyncpg://u:**********@dbhost:5433/d"
        assert db.SQL_URI.get_secret_value() == "postgresql+asyncpg://u:pw@dbhost:5433/d"
        assert str(db.SQL_URI_SYNC) == "postgresql://u:**********@dbhost:5433/d"
        assert db.SQL_URI_SYNC.get_secret_value() == "postgresql://u:pw@dbhost:5433/d"

    def test_dump_never_leaks_password(self):
        db = ConfigDatabase(SQL_PASSWORD=SecretStr("topsecret"))
        assert "topsecret" not in db.model_dump_json()

    def test_pool_recycle_lower_bound(self):
        with pytest.raises(ValueError):
            ConfigDatabase(SQL_POOL_RECYCLE=-2)


class TestConfigEnvironment:
    def test_defaults(self):
        env = ConfigEnvironment()
        assert env.ENVIRONMENT == EnvironmentTypes.DEV
        assert env.DEBUG is False
        assert env.TESTING is False
        assert env.LOG_LEVEL == "INFO"

    def test_app_config_is_assembled(self):
        assert cfg.env.ENVIRONMENT in {e.value for e in EnvironmentTypes}
        assert isinstance(cfg.db, ConfigDatabase)


class TestHelpers:
    @pytest.mark.parametrize(
        "camel, snake",
        [
            ("Users", "users"),
            ("DeliveryOrders", "delivery_orders"),
            ("IPAddress", "ip_address"),
            ("already_snake", "already_snake"),
        ],
    )
    def test_camel_to_snake(self, camel, snake):
        assert camel_to_snake(camel) == snake

    def test_table_names_derive_from_class_names(self):
        assert m.Users.__tablename__ == "users"
        assert m.DeliveryOrders.__tablename__ == "delivery_orders"
        assert m.Invoices.__tablename__ == "invoices"

    def test_is_valid_uuid(self):
        value = uuid.uuid4()
        assert utils.is_valid_uuid(value) is value
        assert utils.is_valid_uuid(str(value)) == value
        assert utils.is_valid_uuid("not-a-uuid") == "not-a-uuid"
