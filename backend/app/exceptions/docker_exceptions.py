from typing import Any, Dict, Optional
from fastapi import status
from .base import BaseAPIException


class DockerError(BaseAPIException):
    """Base Docker operation error"""
    
    def __init__(self, message: str, container_name: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        details = details or {}
        if container_name:
            details["container_name"] = container_name
        
        super().__init__(
            message=message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            details=details
        )


class ContainerNotFoundError(DockerError):
    """Container not found error"""
    
    def __init__(self, container_name: str):
        super().__init__(
            message=f"Container '{container_name}' not found",
            container_name=container_name,
            details={"error_type": "container_not_found"}
        )
        self.status_code = status.HTTP_404_NOT_FOUND


class ContainerAlreadyRunningError(DockerError):
    """Container already running error"""
    
    def __init__(self, container_name: str):
        super().__init__(
            message=f"Container '{container_name}' is already running",
            container_name=container_name,
            details={"error_type": "container_already_running"}
        )
        self.status_code = status.HTTP_409_CONFLICT


class ContainerNotRunningError(DockerError):
    """Container not running error"""
    
    def __init__(self, container_name: str):
        super().__init__(
            message=f"Container '{container_name}' is not running",
            container_name=container_name,
            details={"error_type": "container_not_running"}
        )
        self.status_code = status.HTTP_400_BAD_REQUEST


class ImageBuildError(DockerError):
    """Docker image build error"""
    
    def __init__(self, project_name: str, build_logs: Optional[str] = None):
        details = {"error_type": "image_build_failed", "project_name": project_name}
        if build_logs:
            details["build_logs"] = build_logs
        
        super().__init__(
            message=f"Failed to build Docker image for project '{project_name}'",
            details=details
        )


class ContainerStartError(DockerError):
    """Container start error"""
    
    def __init__(self, container_name: str, reason: Optional[str] = None):
        details = {"error_type": "container_start_failed"}
        if reason:
            details["reason"] = reason
        
        message = f"Failed to start container '{container_name}'"
        if reason:
            message += f": {reason}"
        
        super().__init__(
            message=message,
            container_name=container_name,
            details=details
        )


class ContainerStopError(DockerError):
    """Container stop error"""
    
    def __init__(self, container_name: str, reason: Optional[str] = None):
        details = {"error_type": "container_stop_failed"}
        if reason:
            details["reason"] = reason
        
        message = f"Failed to stop container '{container_name}'"
        if reason:
            message += f": {reason}"
        
        super().__init__(
            message=message,
            container_name=container_name,
            details=details
        )


class ContainerExecError(DockerError):
    """Container command execution error"""
    
    def __init__(self, container_name: str, command: str, exit_code: Optional[int] = None, output: Optional[str] = None):
        details = {
            "error_type": "container_exec_failed",
            "command": command
        }
        
        if exit_code is not None:
            details["exit_code"] = exit_code
        if output:
            details["output"] = output
        
        message = f"Command execution failed in container '{container_name}': {command}"
        
        super().__init__(
            message=message,
            container_name=container_name,
            details=details
        )


class DockerDaemonError(DockerError):
    """Docker daemon connection error"""
    
    def __init__(self, message: str = "Cannot connect to Docker daemon"):
        super().__init__(
            message=message,
            details={"error_type": "docker_daemon_error"}
        )
        self.status_code = status.HTTP_503_SERVICE_UNAVAILABLE


class ImageNotFoundError(DockerError):
    """Docker image not found error"""
    
    def __init__(self, image_name: str):
        super().__init__(
            message=f"Docker image '{image_name}' not found",
            details={"error_type": "image_not_found", "image_name": image_name}
        )
        self.status_code = status.HTTP_404_NOT_FOUND


class InsufficientResourcesError(DockerError):
    """Insufficient system resources error"""
    
    def __init__(self, resource_type: str, required: Optional[str] = None, available: Optional[str] = None):
        details = {
            "error_type": "insufficient_resources",
            "resource_type": resource_type
        }
        
        if required:
            details["required"] = required
        if available:
            details["available"] = available
        
        message = f"Insufficient {resource_type} to start container"
        
        super().__init__(
            message=message,
            details=details
        )
        self.status_code = status.HTTP_507_INSUFFICIENT_STORAGE


class NetworkError(DockerError):
    """Docker network error"""
    
    def __init__(self, network_name: str, operation: str, reason: Optional[str] = None):
        details = {
            "error_type": "network_error",
            "network_name": network_name,
            "operation": operation
        }
        
        if reason:
            details["reason"] = reason
        
        message = f"Network '{network_name}' {operation} failed"
        if reason:
            message += f": {reason}"
        
        super().__init__(
            message=message,
            details=details
        )


class VolumeError(DockerError):
    """Docker volume error"""
    
    def __init__(self, volume_name: str, operation: str, reason: Optional[str] = None):
        details = {
            "error_type": "volume_error",
            "volume_name": volume_name,
            "operation": operation
        }
        
        if reason:
            details["reason"] = reason
        
        message = f"Volume '{volume_name}' {operation} failed"
        if reason:
            message += f": {reason}"
        
        super().__init__(
            message=message,
            details=details
        )