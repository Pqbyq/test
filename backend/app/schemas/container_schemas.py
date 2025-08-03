from pydantic import BaseModel
from typing import Optional, Dict, Any, List
from datetime import datetime

class ContainerBase(BaseModel):
    name: str
    image: Optional[str] = None

class ContainerCreate(ContainerBase):
    project_id: int
    ports: Optional[Dict[str, Any]] = None
    environment: Optional[Dict[str, str]] = None

class ContainerUpdate(BaseModel):
    name: Optional[str] = None
    image: Optional[str] = None
    status: Optional[str] = None
    ports: Optional[Dict[str, Any]] = None
    environment: Optional[Dict[str, str]] = None

class ContainerResponse(ContainerBase):
    id: int
    container_id: Optional[str] = None
    status: Optional[str] = None
    project_id: int
    ports: Optional[Dict[str, Any]] = None
    environment: Optional[Dict[str, str]] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        orm_mode = True

class ContainerStats(BaseModel):
    cpu_percent: float
    memory_usage: int
    memory_limit: int
    memory_percent: float

class ContainerStatus(BaseModel):
    container_id: str
    status: str
    created: str
    stats: Optional[ContainerStats] = None

class ContainerLogs(BaseModel):
    logs: List[str]

class ContainerCommand(BaseModel):
    command: str

class ContainerCommandResult(BaseModel):
    exit_code: int
    output: str