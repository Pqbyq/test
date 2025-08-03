from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import asyncio
import json
from pathlib import Path

from app.api.v1 import projects, containers, files, websocket
from app.core.config import settings
from app.core.database import init_db

app = FastAPI(
    title="Python Project Manager",
    description="Zarządzanie projektami Python z Docker",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(projects.router, prefix="/api/v1/projects", tags=["projects"])
app.include_router(containers.router, prefix="/api/v1/containers", tags=["containers"])
app.include_router(files.router, prefix="/api/v1/files", tags=["files"])

# WebSocket manager
websocket_manager = websocket.ConnectionManager()

@app.websocket("/ws/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: int):
    await websocket_manager.connect(websocket, project_id)
    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message["type"] == "terminal_command":
                result = await execute_container_command(project_id, message["command"])
                await websocket_manager.send_personal_message(
                    json.dumps({"type": "terminal_output", "data": result}),
                    websocket
                )
            elif message["type"] == "get_logs":
                logs = await get_container_logs(project_id)
                await websocket_manager.send_personal_message(
                    json.dumps({"type": "logs", "data": logs}),
                    websocket
                )
                
    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket, project_id)

async def execute_container_command(project_id: int, command: str):
    from app.core.docker_manager import DockerManager
    docker_manager = DockerManager()
    return await docker_manager.exec_command(f"project_{project_id}", command)

async def get_container_logs(project_id: int):
    from app.core.docker_manager import DockerManager
    docker_manager = DockerManager()
    return await docker_manager.get_logs(f"project_{project_id}")

@app.on_event("startup")
async def startup_event():
    init_db()
    projects_dir = Path(settings.PROJECTS_DIR)
    projects_dir.mkdir(exist_ok=True)
    print(f"✅ Python Project Manager started")
    print(f"📁 Projects directory: {projects_dir.absolute()}")
    print(f"🌐 API docs: http://localhost:{settings.BACKEND_PORT}/docs")

@app.get("/")
async def root():
    return {"message": "Python Project Manager API", "status": "running"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=True
    )