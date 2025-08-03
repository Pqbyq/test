"""
Project Management API Endpoints
"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, status, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
import zipfile
import tempfile
import os
import shutil
from pathlib import Path

from app.api.deps import (
    get_database, get_project_service, get_current_user, 
    get_current_admin_user, get_pagination_params, get_search_params
)
from app.schemas.project_schemas import (
    ProjectCreate, ProjectUpdate, ProjectResponse, 
    ProjectStatus, ProjectLogs
)
from app.services.project_service import ProjectService
from app.models.user import User
from app.exceptions.project_exceptions import ProjectError

router = APIRouter()


@router.get("/", response_model=List[ProjectResponse])
async def get_projects(
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service),
    pagination: dict = Depends(get_pagination_params),
    search: dict = Depends(get_search_params),
    status_filter: Optional[str] = Query(None, description="Filter by project status")
):
    """Get all projects for current user"""
    try:
        # Build filters
        filters = {}
        if not current_user.is_admin:
            filters["owner_id"] = current_user.id
        
        if status_filter:
            filters["status"] = status_filter
        
        # Get projects
        if search["search"]:
            # Use search functionality
            projects = project_service.search(
                search["search"],
                ["name", "description"],
                skip=pagination["skip"],
                limit=pagination["limit"]
            )
        else:
            projects = project_service.get_active_multi(
                skip=pagination["skip"],
                limit=pagination["limit"],
                filters=filters
            )
        
        return projects
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get projects: {str(e)}"
        )


@router.get("/stats")
async def get_project_stats(
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Get project statistics"""
    try:
        if current_user.is_admin:
            # Admin sees all project stats
            stats = await project_service.get_project_stats()
        else:
            # Regular user sees only their project stats
            user_projects = await project_service.get_user_projects(current_user.id)
            stats = {
                "total": len(user_projects),
                "running": len([p for p in user_projects if p.status == "running"]),
                "stopped": len([p for p in user_projects if p.status == "stopped"]),
                "error": len([p for p in user_projects if p.status == "error"])
            }
        
        return stats
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get project stats: {str(e)}"
        )


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Get project by ID"""
    try:
        project = await project_service.get_project(project_id)
        
        # Check ownership
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to access this project"
            )
        
        return project
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get project: {str(e)}"
        )


@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project: ProjectCreate,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Create new project"""
    try:
        new_project = await project_service.create_project(project, current_user.id)
        return new_project
    except ProjectError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create project: {str(e)}"
        )


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: int,
    project_update: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Update project"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to modify this project"
            )
        
        updated_project = await project_service.update_project(project_id, project_update)
        return updated_project
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update project: {str(e)}"
        )


@router.delete("/{project_id}")
async def delete_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Delete project"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to delete this project"
            )
        
        success = await project_service.delete_project(project_id)
        if success:
            return {"message": "Project deleted successfully"}
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to delete project"
            )
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete project: {str(e)}"
        )


@router.post("/{project_id}/build")
async def build_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Build project Docker image"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to build this project"
            )
        
        result = await project_service.build_project(project_id)
        return {
            "message": "Project built successfully",
            "container_id": result.get("container_id"),
            "image_id": result.get("image_id")
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to build project: {str(e)}"
        )


@router.post("/{project_id}/start")
async def start_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Start project container"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to start this project"
            )
        
        result = await project_service.start_project(project_id)
        return {
            "message": "Project started successfully",
            "container_id": result.get("container_id"),
            "status": result.get("status")
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start project: {str(e)}"
        )


@router.post("/{project_id}/stop")
async def stop_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Stop project container"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to stop this project"
            )
        
        result = await project_service.stop_project(project_id)
        return {
            "message": "Project stopped successfully",
            "container_id": result.get("container_id"),
            "status": result.get("status")
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to stop project: {str(e)}"
        )


@router.post("/{project_id}/restart")
async def restart_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Restart project container"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to restart this project"
            )
        
        result = await project_service.restart_project(project_id)
        return {
            "message": "Project restarted successfully",
            "container_id": result.get("container_id"),
            "status": result.get("status")
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to restart project: {str(e)}"
        )


@router.get("/{project_id}/status")
async def get_project_status(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Get project container status and stats"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to access this project"
            )
        
        status = await project_service.get_project_status(project_id)
        return status
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get project status: {str(e)}"
        )


@router.get("/{project_id}/logs")
async def get_project_logs(
    project_id: int,
    tail: int = Query(100, ge=1, le=1000, description="Number of log lines to return"),
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Get project container logs"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to access this project"
            )
        
        logs = await project_service.get_project_logs(project_id, tail)
        return {
            "logs": logs,
            "tail": tail,
            "project_id": project_id
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get project logs: {str(e)}"
        )


@router.post("/{project_id}/execute")
async def execute_command(
    project_id: int,
    command_data: Dict[str, str],
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Execute command in project container"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to execute commands in this project"
            )
        
        command = command_data.get("command")
        if not command:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Command is required"
            )
        
        result = await project_service.execute_command(project_id, command)
        return {
            "command": command,
            "exit_code": result.get("exit_code"),
            "output": result.get("output", ""),
            "error": result.get("error")
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to execute command: {str(e)}"
        )


@router.post("/{project_id}/upload")
async def upload_project_files(
    project_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Upload project files (ZIP archive)"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to upload files to this project"
            )
        
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No file provided"
            )
        
        # Validate file type
        if not file.filename.lower().endswith('.zip'):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Only ZIP files are supported"
            )
        
        # Use file service to handle upload
        from app.services.file_service import FileService
        file_service = FileService(project_service.db)
        result = await file_service.upload_files(project_id, file)
        
        # Update project status to ready
        await project_service.update_project(project_id, ProjectUpdate(status="ready"))
        
        return {
            "message": result["message"],
            "extracted_files": result.get("extracted_files", []),
            "total_files": result.get("total_files", 0),
            "filename": file.filename
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload files: {str(e)}"
        )


@router.get("/user/{user_id}")
async def get_user_projects(
    user_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service),
    pagination: dict = Depends(get_pagination_params)
):
    """Get projects for specific user (admin only or own projects)"""
    try:
        # Check permissions
        if not current_user.is_admin and current_user.id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to view other users' projects"
            )
        
        projects = await project_service.get_user_projects(user_id)
        
        # Apply pagination
        skip = pagination["skip"]
        limit = pagination["limit"]
        paginated_projects = projects[skip:skip + limit]
        
        return {
            "projects": paginated_projects,
            "total": len(projects),
            "skip": skip,
            "limit": limit
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get user projects: {str(e)}"
        )


@router.post("/{project_id}/clone")
async def clone_project(
    project_id: int,
    clone_data: Dict[str, str],
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Clone existing project"""
    try:
        # Verify access to source project
        source_project = await project_service.get_project(project_id)
        if not current_user.is_admin and source_project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to clone this project"
            )
        
        new_name = clone_data.get("name")
        if not new_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="New project name is required"
            )
        
        # Create new project with cloned data
        clone_project_data = ProjectCreate(
            name=new_name,
            description=f"Clone of {source_project.name}",
            main_file=source_project.main_file
        )
        
        new_project = await project_service.create_project(clone_project_data, current_user.id)
        
        # Copy files from source to new project
        source_path = Path(source_project.path)
        dest_path = Path(new_project.path)
        
        if source_path.exists():
            for item in source_path.iterdir():
                if item.name not in ['.git', '__pycache__', '.env']:
                    if item.is_file():
                        shutil.copy2(item, dest_path / item.name)
                    elif item.is_dir():
                        shutil.copytree(item, dest_path / item.name, dirs_exist_ok=True)
        
        return {
            "message": "Project cloned successfully",
            "original_project": {
                "id": source_project.id,
                "name": source_project.name
            },
            "cloned_project": {
                "id": new_project.id,
                "name": new_project.name,
                "path": new_project.path
            }
        }
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to clone project: {str(e)}"
        )


@router.get("/{project_id}/export")
async def export_project(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Export project as ZIP file"""
    try:
        # Verify ownership
        project = await project_service.get_project(project_id)
        if not current_user.is_admin and project.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to export this project"
            )
        
        project_path = Path(project.path)
        
        if not project_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project files not found"
            )
        
        # Create temporary ZIP file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.zip') as tmp_file:
            with zipfile.ZipFile(tmp_file, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for root, dirs, files in os.walk(project_path):
                    # Skip hidden directories and cache
                    dirs[:] = [d for d in dirs if not d.startswith('.') and d != '__pycache__']
                    
                    for file in files:
                        if not file.startswith('.') and not file.endswith('.pyc'):
                            file_path = Path(root) / file
                            arc_name = file_path.relative_to(project_path)
                            zipf.write(file_path, arc_name)
            
            tmp_path = tmp_file.name
        
        # Return file response
        filename = f"{project.name.replace(' ', '_')}_export.zip"
        return FileResponse(
            path=tmp_path,
            filename=filename,
            media_type='application/zip'
        )
    except ProjectError as e:
        raise e.to_http_exception()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export project: {str(e)}"
        )


@router.post("/batch-operation")
async def batch_project_operation(
    operation_data: Dict[str, Any],
    current_user: User = Depends(get_current_admin_user),
    project_service: ProjectService = Depends(get_project_service)
):
    """Perform batch operations on multiple projects (admin only)"""
    try:
        operation = operation_data.get("operation")
        project_ids = operation_data.get("project_ids", [])
        
        if not operation or not project_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Operation and project_ids are required"
            )
        
        valid_operations = ["start", "stop", "restart", "delete", "build"]
        if operation not in valid_operations:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid operation. Must be one of: {valid_operations}"
            )
        
        results = []
        for project_id in project_ids:
            try:
                if operation == "start":
                    result = await project_service.start_project(project_id)
                elif operation == "stop":
                    result = await project_service.stop_project(project_id)
                elif operation == "restart":
                    result = await project_service.restart_project(project_id)
                elif operation == "delete":
                    result = await project_service.delete_project(project_id)
                elif operation == "build":
                    result = await project_service.build_project(project_id)
                
                results.append({
                    "project_id": project_id,
                    "success": True,
                    "result": result
                })
            except Exception as e:
                results.append({
                    "project_id": project_id,
                    "success": False,
                    "error": str(e)
                })
        
        successful = len([r for r in results if r["success"]])
        failed = len(results) - successful
        
        return {
            "operation": operation,
            "total_projects": len(project_ids),
            "successful": successful,
            "failed": failed,
            "results": results
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to perform batch operation: {str(e)}"
        )