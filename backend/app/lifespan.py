"""
Application Lifespan Events
Handles startup and shutdown events for the FastAPI application
"""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from app.core.config import settings
from app.core.database import init_db
from app.core.docker_manager import DockerManager


async def startup_event():
    """Application startup tasks"""
    print("🚀 Starting Python Project Manager...")
    
    # Initialize database
    print("📊 Initializing database...")
    init_db()
    
    # Create projects directory
    projects_dir = Path(settings.PROJECTS_DIR)
    projects_dir.mkdir(exist_ok=True)
    print(f"📁 Projects directory: {projects_dir.absolute()}")
    
    # Test Docker connection
    try:
        docker_manager = DockerManager()
        print("🐳 Docker connection established")
    except Exception as e:
        print(f"⚠️ Docker connection failed: {e}")
    
    # Create necessary subdirectories
    (projects_dir / ".templates").mkdir(exist_ok=True)
    (projects_dir / ".backups").mkdir(exist_ok=True)
    
    print("✅ Python Project Manager started successfully")
    print(f"🌐 API docs: http://localhost:{settings.BACKEND_PORT}/docs")
    print(f"📖 ReDoc: http://localhost:{settings.BACKEND_PORT}/redoc")


async def shutdown_event():
    """Application shutdown tasks"""
    print("🛑 Shutting down Python Project Manager...")
    
    # Cleanup tasks here
    # - Close database connections
    # - Clean up temporary files
    # - Stop background tasks
    
    print("✅ Python Project Manager shutdown complete")


@asynccontextmanager
async def lifespan(app):
    """Application lifespan context manager for FastAPI"""
    # Startup
    await startup_event()
    
    yield
    
    # Shutdown
    await shutdown_event()