"""
Container Management API Endpoints
"""

from fastapi import APIRouter, HTTPException, Depends, status
from sqlalchemy.orm import Session
from typing import List, Dict, Any

from app.api.deps import get_database, get_current_user, get_current_admin_user
from app.core.docker_manager import DockerManager
from app.schemas.container_schemas import (
    ContainerResponse, ContainerStats, ContainerLogs, 
    ContainerCommand, ContainerCommandResult
)
from app.models.user import User
from app.exceptions.docker_exceptions import DockerError

router = APIRouter()


@router.get("/", response_model=List[Dict[str, Any]])
async def list_containers(
    current_user: User = Depends(get_current_user)
):
    """List all project containers"""
    try:
        docker_manager = DockerManager()
        containers = await docker_manager.list_project_containers()
        return containers
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list containers: {str(e)}"
        )


@router.get("/{container_name}/status")
async def get_container_status(
    container_name: str,
    current_user: User = Depends(get_current_user)
):
    """Get container status and statistics"""
    try:
        docker_manager = DockerManager()
        status_info = await docker_manager.get_container_status(container_name)
        return status_info
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get container status: {str(e)}"
        )


@router.get("/{container_name}/logs")
async def get_container_logs(
    container_name: str,
    tail: int = 100,
    current_user: User = Depends(get_current_user)
):
    """Get container logs"""
    try:
        # Validate tail parameter
        if tail < 1:
            tail = 100
        elif tail > 1000:
            tail = 1000
        
        docker_manager = DockerManager()
        logs = await docker_manager.get_logs(container_name, tail)
        return {"logs": logs, "tail": tail}
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get container logs: {str(e)}"
        )


@router.post("/{container_name}/exec")
async def execute_command(
    container_name: str,
    command_data: ContainerCommand,
    current_user: User = Depends(get_current_user)
):
    """Execute command in container"""
    try:
        if not command_data.command.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Command cannot be empty"
            )
        
        docker_manager = DockerManager()
        result = await docker_manager.exec_command(container_name, command_data.command)
        
        return {
            "command": command_data.command,
            "exit_code": result.get("exit_code"),
            "output": result.get("output", ""),
            "error": result.get("error")
        }
    except DockerError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute command: {str(e)}"
        )


@router.post("/{container_name}/start")
async def start_container(
    container_name: str,
    current_user: User = Depends(get_current_user)
):
    """Start container"""
    try:
        docker_manager = DockerManager()
        result = await docker_manager.start_container(container_name)
        return {
            "message": f"Container '{container_name}' started successfully",
            "container_id": result.get("container_id"),
            "status": result.get("status")
        }
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start container: {str(e)}"
        )


@router.post("/{container_name}/stop")
async def stop_container(
    container_name: str,
    current_user: User = Depends(get_current_user)
):
    """Stop container"""
    try:
        docker_manager = DockerManager()
        result = await docker_manager.stop_container(container_name)
        return {
            "message": f"Container '{container_name}' stopped successfully",
            "container_id": result.get("container_id"),
            "status": result.get("status")
        }
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to stop container: {str(e)}"
        )


@router.post("/{container_name}/restart")
async def restart_container(
    container_name: str,
    current_user: User = Depends(get_current_user)
):
    """Restart container"""
    try:
        docker_manager = DockerManager()
        result = await docker_manager.restart_container(container_name)
        return {
            "message": f"Container '{container_name}' restarted successfully",
            "container_id": result.get("container_id"),
            "status": result.get("status")
        }
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to restart container: {str(e)}"
        )


@router.delete("/{container_name}")
async def remove_container(
    container_name: str,
    current_user: User = Depends(get_current_user)
):
    """Remove container and its image"""
    try:
        docker_manager = DockerManager()
        result = await docker_manager.remove_container(container_name)
        return {
            "message": f"Container '{container_name}' removed successfully",
            "status": result.get("status")
        }
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to remove container: {str(e)}"
        )


@router.get("/{container_name}/stats")
async def get_container_stats(
    container_name: str,
    current_user: User = Depends(get_current_user)
):
    """Get detailed container statistics"""
    try:
        docker_manager = DockerManager()
        status_info = await docker_manager.get_container_status(container_name)
        
        if status_info.get("status") == "not_found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Container '{container_name}' not found"
            )
        
        return {
            "container_name": container_name,
            "status": status_info.get("status"),
            "stats": status_info.get("stats", {}),
            "created": status_info.get("created"),
            "container_id": status_info.get("container_id")
        }
    except DockerError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get container stats: {str(e)}"
        )


@router.get("/system/info")
async def get_docker_system_info(
    current_user: User = Depends(get_current_admin_user)
):
    """Get Docker system information (admin only)"""
    try:
        docker_manager = DockerManager()
        
        # Get system info from Docker client
        info = docker_manager.client.info()
        version = docker_manager.client.version()
        
        return {
            "docker_version": version.get("Version"),
            "api_version": version.get("ApiVersion"),
            "containers": info.get("Containers"),
            "containers_running": info.get("ContainersRunning"),
            "containers_paused": info.get("ContainersPaused"),
            "containers_stopped": info.get("ContainersStopped"),
            "images": info.get("Images"),
            "memory_total": info.get("MemTotal"),
            "cpu_count": info.get("NCPU"),
            "operating_system": info.get("OperatingSystem"),
            "architecture": info.get("Architecture")
        }
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get Docker system info: {str(e)}"
        )


@router.post("/cleanup")
async def cleanup_unused_containers(
    current_user: User = Depends(get_current_admin_user)
):
    """Clean up unused containers and images (admin only)"""
    try:
        docker_manager = DockerManager()
        
        # Remove stopped containers
        stopped_containers = docker_manager.client.containers.list(
            all=True, 
            filters={"status": "exited"}
        )
        
        removed_containers = []
        for container in stopped_containers:
            if container.name.startswith("project_"):
                container.remove()
                removed_containers.append(container.name)
        
        # Remove unused images
        unused_images = docker_manager.client.images.prune()
        
        return {
            "message": "Cleanup completed successfully",
            "removed_containers": removed_containers,
            "removed_images": unused_images.get("ImagesDeleted", []),
            "space_reclaimed": unused_images.get("SpaceReclaimed", 0)
        }
    except DockerError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to cleanup containers: {str(e)}"
        )