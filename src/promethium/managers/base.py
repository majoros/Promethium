from typing import Generic, List, Optional, Type, TypeVar
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import crud as c

ModelManager = TypeVar("ModelManager", bound=c.CRUDBase)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
CreateDBSchemaType = TypeVar("CreateDBSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)
ReturnSchemaType = TypeVar("ReturnSchemaType", bound=BaseModel)


class BaseManager(
    Generic[ModelManager, CreateSchemaType, CreateDBSchemaType, UpdateSchemaType, ReturnSchemaType]
):
    """
    Thin business-logic layer over a CRUD instance.

    ``model`` is the CRUD object (e.g. ``crud.users``), ``db`` the session every
    call runs in. Subclasses add validation and rules, then delegate here.
    """

    object_name: str = "Object"

    def __init__(self, model: Type[ModelManager], db: AsyncSession):
        self.db = db
        self.model = model
        self.obj: Optional[ReturnSchemaType] = None
        self.objs: Optional[List[ReturnSchemaType]] = None

    async def get_by_pid(self, pid: UUID) -> Optional[ReturnSchemaType]:
        return await self.model.get_by_pid(db=self.db, pid=pid)

    async def get_multiple(self, pids: List[UUID]) -> List[ReturnSchemaType]:
        return await self.model.get_multiple(db=self.db, pids=pids)

    async def get_all(self) -> List[ReturnSchemaType]:
        return await self.model.get_all(db=self.db)

    async def create(self, data: CreateDBSchemaType) -> ReturnSchemaType:
        self.obj = await self.model.create(self.db, data)
        return self.obj

    async def update(self, pid: UUID, data: UpdateSchemaType) -> ReturnSchemaType:
        return await self.model.update(self.db, pid=pid, obj_in=data)

    async def delete(self, pid: UUID) -> bool:
        return await self.model.delete(self.db, pid=pid)

    async def search(
        self, search_options, user_pid: Optional[UUID] = None
    ) -> tuple[int, List[ReturnSchemaType]]:
        return await self.model.basic_search(db=self.db, search_options=search_options, user_pid=user_pid)
