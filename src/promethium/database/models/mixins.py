import uuid
from datetime import datetime as dt, UTC

from sqlalchemy import DateTime, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID


class HasOmid:
    omid: Mapped[uuid.UUID] = mapped_column(
        UUID, primary_key=True, default=uuid.uuid4, info={"searchable": True}
    )


class HasTimestamps:
    created_at: Mapped[dt] = mapped_column(DateTime(timezone=True), default=lambda: dt.now(UTC))
    updated_at: Mapped[dt] = mapped_column(DateTime(timezone=True), default=lambda: dt.now(UTC), onupdate=lambda: dt.now(UTC))


class HasEnabled:
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
