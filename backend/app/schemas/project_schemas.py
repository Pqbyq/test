from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class ProjectBase(BaseModel):
    name: str
    description: Optional[str] = None
    main_file: str = "main.py"

class ProjectCreate(ProjectBase):
    pass

class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    main_file: Optional[str] = None

class ProjectResponse(ProjectBase):
    id: int
    status: str
    path: Optional[str] = None
    port: Optional[int] = None
    owner_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    is_active: bool

    class Config:
        orm_mode = True

class ProjectStatus(BaseModel):
    status: str
    container_id: Optional[str] = None
    stats: Optional[dict] = None
    created: Optional[str] = None

class ProjectLogs(BaseModel):
    logs: list[str]
    tail: int = 100