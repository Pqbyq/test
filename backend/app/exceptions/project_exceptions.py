from typing import Any, Dict, Optional
from fastapi import status
from .base import BaseAPIException


class ProjectError(BaseAPIException):
    """Base project operation error"""
    
    def __init__(self, message: str, project_id: Optional[int] = None, details: Optional[Dict[str, Any]] = None):
        details = details or {}
        if project_id:
            details["project_id"] = project_id
        
        super().__init__(
            message=message,
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details
        )


class ProjectNotFoundError(ProjectError):
    """Project not found error"""
    
    def __init__(self, project_id: int):
        super().__init__(
            message=f"Project with ID '{project_id}' not found",
            project_id=project_id,
            details={"error_type": "project_not_found"}
        )
        self.status_code = status.HTTP_404_NOT_FOUND


class ProjectAlreadyExistsError(ProjectError):
    """Project already exists error"""
    
    def __init__(self, project_name: str):
        super().__init__(
            message=f"Project with name '{project_name}' already exists",
            details={"error_type": "project_already_exists", "project_name": project_name}
        )
        self.status_code = status.HTTP_409_CONFLICT


class ProjectDirectoryError(ProjectError):
    """Project directory operation error"""
    
    def __init__(self, project_id: int, operation: str, reason: Optional[str] = None):
        details = {
            "error_type": "project_directory_error",
            "operation": operation
        }
        
        if reason:
            details["reason"] = reason
        
        message = f"Project directory {operation} failed"
        if reason:
            message += f": {reason}"
        
        super().__init__(
            message=message,
            project_id=project_id,
            details=details
        )


class ProjectFileError(ProjectError):
    """Project file operation error"""
    
    def __init__(self, project_id: int, file_path: str, operation: str, reason: Optional[str] = None):
        details = {
            "error_type": "project_file_error",
            "file_path": file_path,
            "operation": operation
        }
        
        if reason:
            details["reason"] = reason
        
        message = f"File {operation} failed for '{file_path}'"
        if reason:
            message += f": {reason}"
        
        super().__init__(
            message=message,
            project_id=project_id,
            details=details
        )


class ProjectPermissionError(ProjectError):
    """Project permission error"""
    
    def __init__(self, project_id: int, operation: str, user_id: Optional[int] = None):
        details = {
            "error_type": "project_permission_error",
            "operation": operation
        }
        
        if user_id:
            details["user_id"] = user_id
        
        message = f"Permission denied for project {operation}"
        
        super().__init__(
            message=message,
            project_id=project_id,
            details=details
        )
        self.status_code = status.HTTP_403_FORBIDDEN


class ProjectValidationError(ProjectError):
    """Project validation error"""
    
    def __init__(self, field: str, value: Any, reason: str):
        details = {
            "error_type": "project_validation_error",
            "field": field,
            "value": str(value),
            "reason": reason
        }
        
        message = f"Validation failed for field '{field}': {reason}"
        
        super().__init__(
            message=message,
            details=details
        )
        self.status_code = status.HTTP_422_UNPROCESSABLE_ENTITY


class ProjectStateError(ProjectError):
    """Project state error"""
    
    def __init__(self, project_id: int, current_state: str, required_state: str, operation: str):
        details = {
            "error_type": "project_state_error",
            "current_state": current_state,
            "required_state": required_state,
            "operation": operation
        }
        
        message = f"Cannot {operation} project in state '{current_state}'. Required state: '{required_state}'"
        
        super().__init__(
            message=message,
            project_id=project_id,
            details=details
        )


class ProjectConfigurationError(ProjectError):
    """Project configuration error"""
    
    def __init__(self, project_id: int, config_type: str, reason: str):
        details = {
            "error_type": "project_configuration_error",
            "config_type": config_type,
            "reason": reason
        }
        
        message = f"Project configuration error for '{config_type}': {reason}"
        
        super().__init__(
            message=message,
            project_id=project_id,
            details=details
        )


class ProjectDependencyError(ProjectError):
    """Project dependency error"""
    
    def __init__(self, project_id: int, dependency: str, reason: str):
        details = {
            "error_type": "project_dependency_error",
            "dependency": dependency,
            "reason": reason
        }
        
        message = f"Dependency error for '{dependency}': {reason}"
        
        super().__init__(
            message=message,
            project_id=project_id,
            details=details
        )