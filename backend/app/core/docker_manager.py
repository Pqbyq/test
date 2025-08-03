import docker
import asyncio
import json
from typing import Dict, List, Optional
from pathlib import Path
import tempfile
import shutil

from app.core.config import settings
from app.exceptions.docker_exceptions import (
    DockerError, ContainerNotFoundError, ContainerAlreadyRunningError,
    ContainerNotRunningError, ImageBuildError, ContainerStartError,
    ContainerStopError, DockerDaemonError
)

class DockerManager:
    def __init__(self):
        try:
            self.client = docker.from_env()
        except Exception as e:
            raise DockerDaemonError(f"Cannot connect to Docker daemon: {str(e)}")
        
    async def create_project_container(self, project_id: int, project_name: str, project_path: str) -> Dict:
        """Create and start container for project"""
        try:
            container_name = f"project_{project_id}"
            
            # Create Dockerfile for project
            dockerfile_content = f"""
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \\
    gcc \\
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY . /app/

# Install Python dependencies if requirements.txt exists
RUN if [ -f requirements.txt ]; then pip install -r requirements.txt; fi

# Default command
CMD ["python", "-u", "main.py"]
"""
            
            # Write Dockerfile to project directory
            dockerfile_path = Path(project_path) / "Dockerfile"
            with open(dockerfile_path, "w") as f:
                f.write(dockerfile_content)
            
            # Build image
            image_tag = f"project_{project_id}:latest"
            image, build_logs = self.client.images.build(
                path=project_path,
                tag=image_tag,
                rm=True,
                forcerm=True
            )
            
            # Create container
            container = self.client.containers.create(
                image=image_tag,
                name=container_name,
                detach=True,
                stdin_open=True,
                tty=True,
                working_dir="/app",
                volumes={
                    project_path: {"bind": "/app", "mode": "rw"}
                },
                environment={
                    "PYTHONUNBUFFERED": "1"
                }
            )
            
            return {
                "container_id": container.id,
                "container_name": container_name,
                "image_id": image.id,
                "status": "created"
            }
            
        except Exception as e:
            raise ImageBuildError(project_name, str(e))
    
    async def start_container(self, container_name: str) -> Dict:
        """Start container"""
        try:
            container = self.client.containers.get(container_name)
            if container.status == "running":
                raise ContainerAlreadyRunningError(container_name)
            
            container.start()
            
            return {
                "status": "started",
                "container_id": container.id
            }
        except docker.errors.NotFound:
            raise ContainerNotFoundError(container_name)
        except Exception as e:
            raise ContainerStartError(container_name, str(e))
    
    async def stop_container(self, container_name: str) -> Dict:
        """Stop container"""
        try:
            container = self.client.containers.get(container_name)
            if container.status != "running":
                raise ContainerNotRunningError(container_name)
            
            container.stop(timeout=10)
            
            return {
                "status": "stopped",
                "container_id": container.id
            }
        except docker.errors.NotFound:
            raise ContainerNotFoundError(container_name)
        except Exception as e:
            raise ContainerStopError(container_name, str(e))
    
    async def restart_container(self, container_name: str) -> Dict:
        """Restart container"""
        try:
            container = self.client.containers.get(container_name)
            container.restart(timeout=10)
            
            return {
                "status": "restarted",
                "container_id": container.id
            }
        except docker.errors.NotFound:
            raise ContainerNotFoundError(container_name)
        except Exception as e:
            raise DockerError(f"Failed to restart container: {str(e)}", container_name)
    
    async def get_container_status(self, container_name: str) -> Dict:
        """Get container status and stats"""
        try:
            container = self.client.containers.get(container_name)
            
            # Get basic info
            container.reload()
            status = container.status
            
            # Get stats if running
            stats = {}
            if status == "running":
                try:
                    stats_stream = container.stats(stream=False, decode=True)
                    
                    # Calculate CPU percentage
                    cpu_delta = stats_stream["cpu_stats"]["cpu_usage"]["total_usage"] - \
                               stats_stream["precpu_stats"]["cpu_usage"]["total_usage"]
                    system_delta = stats_stream["cpu_stats"]["system_cpu_usage"] - \
                                  stats_stream["precpu_stats"]["system_cpu_usage"]
                    
                    cpu_percent = 0.0
                    if system_delta > 0:
                        cpu_percent = (cpu_delta / system_delta) * len(stats_stream["cpu_stats"]["cpu_usage"]["percpu_usage"]) * 100
                    
                    # Calculate memory usage
                    memory_usage = stats_stream["memory_stats"]["usage"]
                    memory_limit = stats_stream["memory_stats"]["limit"]
                    memory_percent = (memory_usage / memory_limit) * 100
                    
                    stats = {
                        "cpu_percent": round(cpu_percent, 2),
                        "memory_usage": memory_usage,
                        "memory_limit": memory_limit,
                        "memory_percent": round(memory_percent, 2)
                    }
                except:
                    stats = {"cpu_percent": 0, "memory_usage": 0, "memory_limit": 0, "memory_percent": 0}
            
            return {
                "container_id": container.id,
                "status": status,
                "created": container.attrs["Created"],
                "stats": stats
            }
            
        except docker.errors.NotFound:
            return {"status": "not_found"}
        except Exception as e:
            raise DockerError(f"Failed to get container status: {str(e)}", container_name)
    
    async def exec_command(self, container_name: str, command: str) -> Dict:
        """Execute command in container"""
        try:
            container = self.client.containers.get(container_name)
            
            if container.status != "running":
                return {"error": "Container is not running"}
            
            # Execute command
            exec_result = container.exec_run(
                command,
                stdout=True,
                stderr=True,
                stdin=True,
                tty=True,
                detach=False
            )
            
            output = exec_result.output.decode('utf-8') if exec_result.output else ""
            
            return {
                "exit_code": exec_result.exit_code,
                "output": output
            }
            
        except docker.errors.NotFound:
            return {"error": f"Container {container_name} not found"}
        except Exception as e:
            return {"error": f"Failed to execute command: {str(e)}"}
    
    async def get_logs(self, container_name: str, tail: int = 100) -> List[str]:
        """Get container logs"""
        try:
            container = self.client.containers.get(container_name)
            
            logs = container.logs(
                stdout=True,
                stderr=True,
                timestamps=True,
                tail=tail
            ).decode('utf-8')
            
            return logs.split('\n') if logs else []
            
        except docker.errors.NotFound:
            return [f"Container {container_name} not found"]
        except Exception as e:
            return [f"Failed to get logs: {str(e)}"]
    
    async def remove_container(self, container_name: str) -> Dict:
        """Remove container and its image"""
        try:
            container = self.client.containers.get(container_name)
            
            # Stop if running
            if container.status == "running":
                container.stop(timeout=10)
            
            # Get image before removing container
            image_id = container.image.id
            
            # Remove container
            container.remove(force=True)
            
            # Remove image
            try:
                self.client.images.remove(image_id, force=True)
            except:
                pass  # Image might be used by other containers
            
            return {"status": "removed"}
            
        except docker.errors.NotFound:
            return {"status": "not_found"}
        except Exception as e:
            raise DockerError(f"Failed to remove container: {str(e)}", container_name)
    
    async def list_project_containers(self) -> List[Dict]:
        """List all project containers"""
        try:
            containers = self.client.containers.list(
                all=True,
                filters={"name": "project_"}
            )
            
            result = []
            for container in containers:
                result.append({
                    "id": container.id,
                    "name": container.name,
                    "status": container.status,
                    "image": container.image.tags[0] if container.image.tags else "unknown",
                    "created": container.attrs["Created"]
                })
            
            return result
            
        except Exception as e:
            raise DockerError(f"Failed to list containers: {str(e)}")