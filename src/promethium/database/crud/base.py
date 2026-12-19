from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    List,
    Optional,
    Sequence,
    Tuple,
    TypeVar,
    Union,
)

from loguru import logger
from pydantic import BaseModel
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Integer,
    String,
    Uuid,
    and_,
    cast,
    delete,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select
from sqlalchemy.sql.selectable import Join

from ... import cfg
from ...schemas import SearchOptions
from ..engine import PromethiumBase


def _parse_iso_datetime(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _parse_iso_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()


def _build_datetime_range_filter(col, value, date_only: bool = False):
    """
    Build a range filter for DateTime or Date columns from a two-element
    [start, end] list of ISO strings. Either end may be empty/None.
    """
    if not isinstance(value, list) or len(value) != 2:
        return None
    parse = _parse_iso_date if date_only else _parse_iso_datetime
    start = parse(value[0])
    end = parse(value[1])
    if start and end:
        return and_(col >= start, col <= end)
    if start:
        return col >= start
    if end:
        return col <= end
    return None


ModelType = TypeVar("ModelType", bound=PromethiumBase)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)
FilterSchemaType = TypeVar("FilterSchemaType", bound=BaseModel)
SchemaType = TypeVar("SchemaType", bound=BaseModel)


class CRUDBase(
    Generic[SchemaType, CreateSchemaType, UpdateSchemaType, FilterSchemaType]
):
    # Column names a non-empty ``SearchOptions.global_filter`` matches against
    # with a case-insensitive substring OR. Subclasses list their human-readable
    # text columns; an empty tuple leaves the global filter unapplied.
    global_search_columns: tuple[str, ...] = ()

    # Columns that must never be filtered or sorted through the search API
    # (secrets would leak through substring and ordering oracles).
    unsearchable_columns: tuple[str, ...] = ()

    # Name of the column holding the owning user's pid; basic_search filters on it
    # when search_options.limit_by_user is set.
    owner_column: Optional[str] = None

    def __init__(self, model: type[ModelType], schema: type[SchemaType]):
        self.model = model
        self.schema = schema

    # -----------------------------
    # Debug helpers
    # -----------------------------
    @staticmethod
    def _sql_trace(db: AsyncSession, query: Select) -> None:
        # compile is expensive; keep it lazy
        bind = db.get_bind()
        if bind is None:
            return

        if cfg.env.DEBUG:
            logger.opt(lazy=True).debug(
                "Search Query: {sql}",
                sql=lambda: query.compile(
                    dialect=bind.dialect,
                    compile_kwargs={"literal_binds": True},
                ),
            )

    # -----------------------------
    # Conversion helpers
    # -----------------------------
    def _convert(self, data: Optional[Sequence[Any]]) -> List[SchemaType]:
        if not data:
            return []
        # IMPORTANT: v2 needs from_attributes=True for ORM instances
        return [self.schema.model_validate(obj, from_attributes=True) for obj in data]

    # -----------------------------
    # Read
    # -----------------------------
    async def get_by_pid(
        self,
        db: AsyncSession,
        pid: uuid.UUID,
        include_pending: bool = True,
    ) -> Optional[SchemaType]:
        stmt = select(self.model).where(self.model.pid == pid)

        if hasattr(self.model, "pending") and not include_pending:
            stmt = stmt.where(self.model.pending.is_(False))

        result = await db.execute(stmt)
        # intentional: scalar_one raises on missing asset
        obj = result.scalar_one()
        if obj is None:
            return None
        return self.schema.model_validate(obj, from_attributes=True)

    async def get_multiple(
        self,
        db: AsyncSession,
        pids: List[uuid.UUID],
        include_pending: bool = True,
    ) -> List[SchemaType]:
        stmt = select(self.model).where(self.model.pid.in_(pids))

        if hasattr(self.model, "pending") and not include_pending:
            stmt = stmt.where(self.model.pending.is_(False))

        result = await db.execute(stmt)
        objs = result.scalars().all()
        return self._convert(objs)

    async def get_all(
        self,
        db: AsyncSession,
        include_pending: bool = False,
    ) -> List[SchemaType]:
        stmt = select(self.model)

        if hasattr(self.model, "pending") and not include_pending:
            stmt = stmt.where(self.model.pending.is_(False))

        result = await db.execute(stmt)
        objs = result.scalars().all()
        return self._convert(objs)

    # -----------------------------
    # Search
    # -----------------------------
    def _global_filter_clause(self, root_model: type[PromethiumBase], raw: str | None):
        """OR of ILIKE matches over ``global_search_columns`` for a non-blank term, else None."""
        term = (raw or "").strip()
        if not term:
            return None
        columns = [
            getattr(root_model, name)
            for name in self.global_search_columns
            if hasattr(root_model, name)
        ]
        if not columns:
            return None
        pattern = f"%{term}%"
        return or_(*[col.ilike(pattern) for col in columns])

    async def basic_search(
        self,
        db: AsyncSession,
        search_options: SearchOptions,
        raw_return: bool = False,
        query: Optional[Select] = None,
        global_filter_callback: Optional[Callable[[Select], Select]] = None,
        root_model: Optional[type[PromethiumBase]] = None,
        user_pid: Optional[uuid.UUID] = None,
    ) -> Tuple[int | None, List[SchemaType] | Sequence[Row[Any]]]:
        if root_model is None:
            root_model = self.model

        # Pull info dict from __table_args__ (if present)
        root_model_info: Optional[dict[str, Any]] = None
        table_args = getattr(root_model, "__table_args__", None)
        if table_args:
            for arg in table_args:
                if isinstance(arg, dict) and arg.get("info"):
                    root_model_info = arg["info"]

        # -----------------------------
        # Ordering
        # -----------------------------
        order_by = []
        for s in search_options.sorting:
            if s.id not in self.unsearchable_columns and hasattr(root_model, s.id):
                col = getattr(root_model, s.id)
                order_by.append(
                    col.desc().nulls_last() if s.desc else col.asc().nulls_last()
                )

        if not order_by:
            default_sort = (root_model_info or {}).get("default_sort")
            if default_sort and hasattr(root_model, default_sort):
                col = getattr(root_model, default_sort)
                if (root_model_info or {}).get("default_sort_desc", False):
                    order_by.append(col.desc())
                else:
                    order_by.append(col.asc())
            else:
                order_by.append(root_model.pid.desc())

        if query is None:
            query = select(root_model)

        # -----------------------------
        # Filtering
        # -----------------------------

        if global_filter_callback:
            query = global_filter_callback(query)

        # Per-column filters, AND-ed together
        if search_options.filters:
            filters = []
            for f in search_options.filters:
                if f.id.split(".", 1)[0] in self.unsearchable_columns:
                    continue
                # Handle JSONB path notation (e.g., "rdata.type")
                if "." in f.id:
                    parts = f.id.split(".", 1)
                    base_col_name = parts[0]
                    json_path = parts[1]

                    if not hasattr(root_model, base_col_name):
                        continue

                    base_col = getattr(root_model, base_col_name)

                    # Check if the base column is JSON / JSONB
                    try:
                        base_col_type = base_col.property.columns[0].type
                    except (AttributeError, IndexError):
                        continue

                    if isinstance(base_col_type, JSON):
                        # Use JSONB ->> operator for text extraction
                        # The [] operator uses -> (returns JSONB), but we need ->> (returns text)
                        # Using op('->>') with literal() to explicitly use the text extraction operator
                        json_field = base_col.op('->>', return_type=String)(literal(json_path))
                        if isinstance(f.value, list):
                            filters.append(json_field.in_(f.value))
                        else:
                            filters.append(json_field.ilike(f"%{f.value}%"))
                        continue

                if not hasattr(root_model, f.id):
                    continue

                col = getattr(root_model, f.id)

                # This is an ORM InstrumentedAttribute; pull the underlying SA type
                # NOTE: this assumes it's a ColumnProperty
                try:
                    col_type = col.property.columns[0].type
                except (AttributeError, IndexError):
                    continue

                if isinstance(col_type, DateTime):
                    range_filter = _build_datetime_range_filter(col, f.value)
                    if range_filter is not None:
                        filters.append(range_filter)
                elif isinstance(col_type, Date):
                    range_filter = _build_datetime_range_filter(col, f.value, date_only=True)
                    if range_filter is not None:
                        filters.append(range_filter)
                elif isinstance(col_type, Enum):
                    # If the value is a list assume strings and do an in_
                    if isinstance(f.value, list):
                        filters.append(cast(col, String).in_(f.value))
                    # if not list cast to string for less-fragile partial matching aligned with frontend filters
                    else:
                        filters.append(cast(col, String).ilike(f"%{f.value}%"))
                elif isinstance(col_type, String):
                    if isinstance(f.value, list):
                        filters.append(col.in_(f.value))
                    else:
                        filters.append(col.ilike(f"%{f.value}%"))
                elif isinstance(col_type, Integer):
                    filters.append(col == int(f.value))
                elif isinstance(col_type, Boolean):
                    filters.append(
                        col.is_(str(f.value).lower() in ("true", "1", "yes", "enabled", "active"))
                    )
                elif isinstance(col_type, Uuid):
                    if isinstance(f.value, list):
                        filters.append(col.in_([uuid.UUID(str(v)) for v in f.value]))
                    else:
                        filters.append(col == uuid.UUID(str(f.value)))

            if filters:
                query = query.where(and_(*filters))

        global_clause = self._global_filter_clause(root_model, search_options.global_filter)
        if global_clause is not None:
            query = query.where(global_clause)

        if search_options.limit_by_enabled and hasattr(root_model, "enabled"):
            query = query.where(getattr(root_model, "enabled").is_(True))

        if (
            search_options.limit_by_user
            and user_pid is not None
            and self.owner_column
            and hasattr(root_model, self.owner_column)
        ):
            query = query.where(getattr(root_model, self.owner_column) == user_pid)

        if order_by:
            query = query.order_by(*order_by)

        # DISTINCT is only needed when a join can fan a root row into duplicates.
        # That happens solely when global_filter traverses a to-many relationship
        # (compile_query adds a JOIN). Ownership filters use IN (subquery) semi-joins
        # and selectinload runs separate queries, so neither produces duplicates.
        # Skipping DISTINCT otherwise avoids a full-table sort over every column
        # (including large JSON blobs) on the common, join-free path.
        if any(isinstance(f, Join) for f in query.get_final_froms()):
            query = query.distinct()

        # -----------------------------
        # Pagination
        # -----------------------------
        total_count: Optional[int] = None
        if search_options.size > -1:
            self._sql_trace(db=db, query=query)
            count_stmt = select(func.count()).select_from(query.subquery())
            total_count = (await db.execute(count_stmt)).scalar_one()
            query = query.offset(search_options.start).limit(search_options.size)

        # -----------------------------
        # Execute
        # -----------------------------
        self._sql_trace(db=db, query=query)
        result = await db.execute(query)

        if raw_return:
            rows = result.all()
            if total_count is None:
                total_count = len(rows)
            return total_count, rows

        objs = result.scalars().all()
        if total_count is None:
            total_count = len(objs)
        return total_count, self._convert(objs)

    # -----------------------------
    # Create / Update
    # -----------------------------
    async def create(
        self,
        db: AsyncSession,
        obj_in: CreateSchemaType,
        commit: bool = True,
    ) -> SchemaType:
        db_obj = self.model(**obj_in.model_dump(mode="python"))
        db.add(db_obj)

        await db.flush()
        if commit:
            await db.commit()

        # If DB sets defaults (server_default, triggers), refresh makes sense
        await db.refresh(db_obj)
        return self.schema.model_validate(db_obj, from_attributes=True)

    async def clear_pending(
        self,
        db: AsyncSession,
        pid: uuid.UUID,
        commit: bool = True,
    ) -> SchemaType:
        db_obj = await db.get(self.model, pid)
        if db_obj is None:
            raise KeyError(f"{self.model.__name__} not found: {pid}")

        if hasattr(self.model, "pending"):
            setattr(db_obj, "pending", False)

        await db.flush()
        if commit:
            await db.commit()

        await db.refresh(db_obj)
        return self.schema.model_validate(db_obj, from_attributes=True)

    async def update(
        self,
        db: AsyncSession,
        pid: uuid.UUID,
        obj_in: Union[UpdateSchemaType, Dict[str, Any]],
        commit: bool = True,
        clear_pending: bool = True,
    ) -> SchemaType:
        db_obj = await db.get(self.model, pid)
        if db_obj is None:
            raise KeyError(f"{self.model.__name__} not found: {pid}")

        if isinstance(obj_in, BaseModel):
            update_data = obj_in.model_dump(mode="python", exclude_unset=True)
        else:
            update_data = dict(obj_in)

        for key, val in update_data.items():
            if hasattr(db_obj, key):
                setattr(db_obj, key, val)

        if hasattr(self.model, "pending") and clear_pending:
            setattr(db_obj, "pending", False)

        await db.flush()
        if commit:
            await db.commit()

        await db.refresh(db_obj)
        return self.schema.model_validate(db_obj, from_attributes=True)


    # -----------------------------
    # Delete
    # -----------------------------
    async def delete(
        self,
        db: AsyncSession,
        pid: uuid.UUID,
        commit: bool = True,
    ) -> bool:
        stmt = delete(self.model).where(self.model.pid == pid)
        result = await db.execute(stmt)

        if commit:
            await db.commit()

        return (result.rowcount or 0) > 0
