import asyncio
import time
import uuid
from typing import Union, Dict, Any, Optional

from . import exceptions as exp


def is_valid_uuid(uuid_string) -> Union[uuid.UUID, str]:
    if isinstance(uuid_string, uuid.UUID):
        return uuid_string
    try:
        return uuid.UUID(uuid_string)
    except ValueError:
        return uuid_string
