from datetime import date, datetime as dt
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions


class UserRoles(str, Enum):
    """
    Application roles.
    """

    ADMIN = "ADMIN"
    DISPATCHER = "DISPATCHER"
    DRIVER = "DRIVER"


class UserBase(BaseModel):
    """
    Shared fields for user objects.
    """

    email: str = Field(
        max_length=255,
        title="Email",
        description="Login email address. Unique.",
    )

    first_name: str = Field(
        max_length=100,
        title="First Name",
        description="User's given name.",
    )

    last_name: str = Field(
        max_length=100,
        title="Last Name",
        description="User's family name.",
    )

    phone: Optional[str] = Field(
        default=None,
        max_length=32,
        title="Phone",
        description="Contact phone number.",
    )

    role: UserRoles = Field(
        default=UserRoles.DISPATCHER,
        title="Role",
        description="Application role that controls what the user may do.",
    )

    enabled: bool = Field(
        default=True,
        title="Enabled",
        description="Whether the user may log in.",
    )

    license_number: Optional[str] = Field(
        default=None,
        max_length=64,
        title="License Number",
        description="Driver's license number. Drivers only.",
    )

    license_expires_on: Optional[date] = Field(
        default=None,
        title="License Expires On",
        description="Driver's license expiration date. Drivers only.",
    )

    hire_date: Optional[date] = Field(
        default=None,
        title="Hire Date",
        description="Date the driver was hired. Drivers only.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class UserCreate(UserBase):
    """
    API payload for creating a user.
    """

    password: str = Field(
        min_length=8,
        max_length=128,
        title="Password",
        description="Plaintext password. Hashed before storage, never stored or returned.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class UserDBCreate(UserBase):
    """
    Internal schema for database insertion of a user. Carries the password hash,
    never the plaintext password.
    """

    hashed_password: str = Field(
        title="Hashed Password",
        description="Password hash produced by the manager layer.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class UserUpdate(BaseModel):
    """
    API payload for partially updating an existing user.
    """

    email: Optional[str] = Field(
        default=None,
        max_length=255,
        title="Email",
        description="Updated login email address.",
    )

    first_name: Optional[str] = Field(
        default=None,
        max_length=100,
        title="First Name",
        description="Updated given name.",
    )

    last_name: Optional[str] = Field(
        default=None,
        max_length=100,
        title="Last Name",
        description="Updated family name.",
    )

    phone: Optional[str] = Field(
        default=None,
        max_length=32,
        title="Phone",
        description="Updated contact phone number.",
    )

    role: Optional[UserRoles] = Field(
        default=None,
        title="Role",
        description="Updated application role.",
    )

    enabled: Optional[bool] = Field(
        default=None,
        title="Enabled",
        description="Enable/disable the user.",
    )

    license_number: Optional[str] = Field(
        default=None,
        max_length=64,
        title="License Number",
        description="Updated driver's license number.",
    )

    license_expires_on: Optional[date] = Field(
        default=None,
        title="License Expires On",
        description="Updated driver's license expiration date.",
    )

    hire_date: Optional[date] = Field(
        default=None,
        title="Hire Date",
        description="Updated hire date.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class User(UserBase):
    """
    Full user representation returned by the API. Never includes the password hash.
    """

    pid: UUID = Field(
        title="PID",
        description="Unique identifier for this user object.",
    )

    last_login_at: Optional[dt] = Field(
        default=None,
        title="Last Login At",
        description="Timestamp of the most recent successful login.",
    )

    created_at: Optional[dt] = Field(
        default=None,
        title="Created At",
        description="Timestamp when the user record was created.",
    )

    updated_at: Optional[dt] = Field(
        default=None,
        title="Updated At",
        description="Timestamp when the user record was last updated.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class UserSearchOptions(SearchOptions):
    """
    Search and filtering options for querying users.
    """

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
