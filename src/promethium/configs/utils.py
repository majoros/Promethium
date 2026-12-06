from dataclasses import dataclass
from typing import Any

from pydantic import GetCoreSchemaHandler
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import core_schema

from .. import exceptions as exp


@dataclass(frozen=True)
class CustomSecret:
    """
    Represents a secret value with two explicit representations:

    - real: the actual sensitive value (never serialized or logged implicitly)
    - safe: a redacted / safe string used for display, logging, and JSON output

    This type is intentionally NOT a str to preserve a hard safety boundary.
    """
    real: str
    safe: str = "**********"

    def get_secret_value(self) -> str:
        """Explicitly unwrap the real secret."""
        return self.real

    def __str__(self) -> str:
        """Safe-by-default string representation."""
        return self.safe

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.safe})"

    # ---------------------------------------------------------------------
    # Pydantic v2 integration hooks
    # ---------------------------------------------------------------------

    @classmethod
    def __get_pydantic_core_schema__(
        cls,
        source_type: Any,
        handler: GetCoreSchemaHandler,
    ) -> core_schema.CoreSchema:
        """
        Tell Pydantic HOW to validate, coerce, and serialize this custom type.

        This method is used at *runtime* to build the validation and
        serialization pipeline for models that include CustomSecret.

        Without this method, Pydantic only knows how to do:
            isinstance(value, CustomSecret)

        ...which is insufficient for JSON serialization and OpenAPI.
        """

        def validate(v: Any) -> CustomSecret:
            """
            Validation / coercion logic for CustomSecret.

            Allows:
            - CustomSecret -> CustomSecret (pass-through)
            - str -> CustomSecret(real=str, safe="********")

            Rejects:
            - Any other input types
            """
            if isinstance(v, cls):
                return v
            if isinstance(v, str):
                # When a raw string is provided, treat it as the real secret
                # and apply the default safe representation.
                return cls(real=v)
            raise exp.PromethiumValueError("CustomSecret must be str or CustomSecret", "Secret")

        return core_schema.no_info_plain_validator_function(
            validate,
            serialization=core_schema.plain_serializer_function_ser_schema(
                # Serialization logic:
                #
                # This controls how the value is emitted when:
                # - model_dump()
                # - model_dump_json()
                # - FastAPI responses
                #
                # We ALWAYS emit the safe/redacted value here.
                lambda v: v.safe,
                return_schema=core_schema.str_schema(),
            ),
        )

    @classmethod
    def __get_pydantic_json_schema__(
        cls,
        core_schema: core_schema.CoreSchema,
        handler,
    ) -> JsonSchemaValue:
        """
        Tell Pydantic HOW this type should appear in generated JSON Schema
        and OpenAPI documentation.

        This method does NOT affect runtime behavior.

        It exists solely for:
        - OpenAPI / Swagger UI
        - Client code generation
        - Documentation correctness
        """
        return {
            "type": "string",
            "format": "password",
            "examples": ["********"],
            "description": "Secret value (redacted)",
        }
