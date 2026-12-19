from __future__ import annotations

import json
from datetime import datetime as dt, UTC
from typing import (
    Union,
    Dict,
    Annotated,
    List,
    Optional,
    Any,
    TypeVar,
    Generic,
)
import uuid

from .. import exceptions as exp
from pydantic import (
    BaseModel,
    Field,
    UUID4,
    AfterValidator,
    ConfigDict,
    model_validator,
    SecretStr,
)

# The UUID4 does not course the string into a UUID for object this is resolves that.
ObjectId = UUID4 | Annotated[str, AfterValidator(lambda x: uuid.UUID(x, version=4))]

ResponseDataType = TypeVar("ResponseDataType", covariant=True)

SecretKey = Union[bytes, str]


#############################################
## Response definition
#############################################
class TableResponseMeta(BaseModel):
    """
    Table metadata returned by endpoints that provide tabular results.
    """

    total_row_count: int = Field(
        alias="totalRowCount",
        title="Total Row Count",
        description="The total number of rows in the table.",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ResponseBase(BaseModel):
    """
    Base response wrapper that provides table metadata.
    """

    meta: TableResponseMeta = Field(
        title="Meta",
        description="Metadata about the response (e.g., table pagination totals).",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ResponseError(BaseModel):
    """
    Structured error object for API responses.
    """

    field: str = Field(
        default="",
        title="Field",
        description="Specific field or data element related to the error, when known.",
    )

    label: str = Field(
        default="",
        title="Label",
        description="Short, human-friendly error label suitable for UI display (when appropriate).",
    )

    message: str = Field(
        default="",
        title="Message",
        description=(
            "More specific error message than the top-level message; primarily for troubleshooting "
            "rather than end-user display."
        ),
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ResponseMeta(BaseModel):
    """
    Standard response metadata for OverMind API responses.
    """

    total_row_count: Optional[int] = Field(
        default=-1,
        title="Total Row Count",
        description="The total number of rows in the table (when applicable).",
    )

    timestamp: Optional[dt] = Field(
        default_factory=lambda: dt.now(UTC),
        title="Timestamp",
        description="The timestamp when the response was generated.",
    )

    api_version: Optional[str] = Field(
        default="v1",
        title="API Version",
        description="The API version.",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PromethiumResponse(BaseModel, Generic[ResponseDataType]):
    """
    Generic OverMind API response wrapper.
    """

    status: str = Field(
        default="SUCCESS",
        title="Status",
        description='The named outcome of the request (e.g., ``"SUCCESS"``, ``"ERROR"``).',
    )

    code: int = Field(
        default=2000,
        title="Code",
        description=(
            "Programmatic representation of the outcome, loosely aligned with HTTP status semantics "
            "(e.g., series for success, client error, server error)."
        ),
    )

    message: str = Field(
        default="",
        title="Message",
        description="Human-readable summary of the response outcome.",
    )

    data: Optional[ResponseDataType] = Field(
        default=None,
        title="Data",
        description="Payload returned on success. Structure depends on the specific endpoint.",
    )

    errors: Optional[List[ResponseError]] = Field(
        default=None,
        title="Errors",
        description="Error information returned on failure.",
    )

    debug: Optional[Any] = Field(
        default=None,
        title="Debug",
        description=(
            "Optional diagnostics for debugging purposes (e.g., Python tracebacks, detailed SQL errors). "
            "Not intended for end-user display."
        ),
    )
    context: Dict[str, Any] = Field(
        default_factory=dict,
        title="context",
        description="Additional context about the request.",
    )

    meta: ResponseMeta = Field(
        default_factory=ResponseMeta,
        title="Meta",
        description="Metadata about the response and, when relevant, about the returned data.",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


#############################################
## Search definition
#############################################
class SearchSorting(BaseModel):
    """
    Single sorting rule for a table query.
    """

    id: str = Field(
        ...,
        title="Column ID",
        description="mapped_column ID to sort by.",
    )

    desc: bool = Field(
        ...,
        title="Descending",
        description="True if descending sort.",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class SearchFilter(BaseModel):
    """
    Single filter rule for a table query.
    """

    id: str = Field(
        ...,
        title="Column ID",
        description="mapped_column ID to filter.",
    )

    value: Union[str, bool, int, uuid.UUID, List[Optional[str]]] = Field(
        ...,
        title="Value",
        description="Filter value. String for text filters, list of two strings for DateTime range filters.",
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


def _parse_json(raw, item_cls):
    """Parse a JSON string."""
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError) as e:
        raise exp.PromethiumValueError("Malformed search parameter", object_name=item_cls.__name__) from e


def _coerce_json_entry(raw_str, item_cls):
    """Parse a JSON string entry and return a list of item_cls instances."""
    parsed = _parse_json(raw_str, item_cls)
    if isinstance(parsed, dict):
        return [item_cls(**parsed)]
    if isinstance(parsed, list):
        return [item_cls(**obj) for obj in parsed if isinstance(obj, dict)]
    return []


def _parse_search_list(raw, item_cls):
    """Normalize a sorting/filters value into a list of item_cls instances."""
    if isinstance(raw, str):
        raw = _parse_json(raw, item_cls)
    if not isinstance(raw, list):
        return []
    result = []
    for entry in raw:
        if isinstance(entry, item_cls):
            result.append(entry)
        elif isinstance(entry, dict):
            result.append(item_cls(**entry))
        elif isinstance(entry, str):
            result.extend(_coerce_json_entry(entry, item_cls))
    return result


def process_sorting(values: Dict[str, Any]) -> Dict[str, Any]:
    if "sorting" in values:
        values["sorting"] = _parse_search_list(values["sorting"], SearchSorting)
    return values


def process_filters(values: Dict[str, Any]) -> Dict[str, Any]:
    if "filters" in values:
        values["filters"] = _parse_search_list(values["filters"], SearchFilter)
    return values


class SearchOptions(BaseModel):
    """
    Common pagination, sorting, and filtering options for list/table endpoints.
    """

    start: int = Field(
        default=0,
        title="Start",
        description="Zero-based index of the current page.",
    )

    size: int = Field(
        default=10,
        title="Size",
        description="Number of rows per page.",
    )

    sorting: List[SearchSorting] = Field(
        default_factory=list,
        title="Sorting",
        description="List of sorting rules.",
    )

    filters: List[SearchFilter] = Field(
        default_factory=list,
        title="Filters",
        description="List of column filters.",
    )

    global_filter: Optional[str] = Field(
        alias="globalFilter",
        validation_alias="globalFilter",
        serialization_alias="globalFilter",
        default=None,
        title="Global Filter",
        description="Case-insensitive substring matched against the object's searchable text columns (OR), combined with filters (AND). Blank is ignored.",
    )

    limit_by_enabled: Optional[bool] = Field(
        default=False,
        title="Limit By Enabled",
        description="Only return enabled objects.",
    )

    limit_by_user: Optional[bool] = Field(
        default=False,
        title="Limit By User",
        description="Only return objects owned by calling user.",
    )

    @model_validator(mode="before")
    def parse_json_fields(cls, values: Dict[str, Any]) -> Dict[str, Any]:
        values = process_sorting(values)
        values = process_filters(values)
        return values

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class SecretKeys(BaseModel):
    primary: SecretStr
    fallback: Optional[SecretStr] = None


    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True
    )
