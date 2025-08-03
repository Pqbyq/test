import os
from pydantic import BaseSettings
from pathlib import Path

class Settings(BaseSettings):
    # Server
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    
    # Database
    DATABASE_URL: str = "sqlite:///./projects.db"
    
    # Projects
    PROJECTS_DIR: str = "./projects"
    
    # Docker
    DOCKER_SOCKET: str = "/var/run/docker.sock"
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    
    # Security
    SECRET_KEY: str = "your-secret-key-here"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()