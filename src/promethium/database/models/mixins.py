import uuid
from datetime import datetime as dt, UTC

from sqlalchemy import DateTime, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Uuid


class HasPid:
    pid: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, info={"searchable": True}
    )


class HasTimestamps:
    created_at: Mapped[dt] = mapped_column(DateTime(timezone=True), default=lambda: dt.now(UTC), info={"searchable": True})
    updated_at: Mapped[dt] = mapped_column(DateTime(timezone=True), default=lambda: dt.now(UTC), onupdate=lambda: dt.now(UTC), info={"searchable": True})


class HasEnabled:
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, info={"searchable": True})
