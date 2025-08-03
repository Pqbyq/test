from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class BaseSchema(BaseModel):
    class Config:
        orm_mode = True

class BaseResponse(BaseSchema):
    id: int
    created_at: datetime
    updated_at: datetime
    is_active: bool

class PaginationParams(BaseModel):
    skip: int = 0
    limit: int = 100

class SuccessResponse(BaseModel):
    message: str
    success: bool = True

class ErrorResponse(BaseModel):
    message: str
    success: bool = False
    details: Optional[dict] = None