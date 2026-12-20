from datetime import date, datetime as dt
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .base import SearchOptions

PASSWORD_MIN_LENGTH = 8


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

    password: Optional[str] = Field(
        default=None,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=128,
        title="Password",
        description="Initial login password, set by an administrator. At least 8 characters.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class UserDBCreate(UserBase):
    """
    Internal schema for database insertion of a user. Carries the password hash
    (never the plain password) and the external sign-in provider columns.
    """

    password_hash: Optional[str] = Field(
        default=None,
        title="Password Hash",
        description="Argon2 hash of the login password. Null when no password is set.",
    )

    auth_provider: Optional[str] = Field(
        default=None,
        title="Auth Provider",
        description="External sign-in provider. Reserved for future use.",
    )

    provider_subject: Optional[str] = Field(
        default=None,
        title="Provider Subject",
        description="User id at the external sign-in provider. Reserved for future use.",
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

    password: Optional[str] = Field(
        default=None,
        min_length=PASSWORD_MIN_LENGTH,
        max_length=128,
        title="Password",
        description="New login password. Resets the user's password; at least 8 characters.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class User(UserBase):
    """
    Full user representation returned by the API.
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


class UserCredentials(User):
    """
    Internal: a user plus the password hash, used by the manager to verify a
    login. Never returned from a route.
    """

    password_hash: Optional[str] = Field(
        default=None,
        title="Password Hash",
        description="Argon2 hash of the login password.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class LoginRequest(BaseModel):
    """
    Credentials submitted to sign in.
    """

    email: str = Field(
        max_length=255,
        title="Email",
        description="Login email address.",
    )

    password: str = Field(
        min_length=1,
        max_length=128,
        title="Password",
        description="Login password.",
    )

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class ChangePasswordRequest(BaseModel):
    """
    Payload for the signed-in user changing their own password.
    """

    current_password: str = Field(
        min_length=1,
        max_length=128,
        title="Current Password",
        description="The user's current password.",
    )

    new_password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=128,
        title="New Password",
        description="The new password. At least 8 characters.",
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
