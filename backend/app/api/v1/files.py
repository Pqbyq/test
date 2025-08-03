"""
File Management API Endpoints
"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, status
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import mimetypes

from app.api.deps import get_database, get_file_service, get_current_user, validate_project_ownership
from app.services.file_service import FileService
from app.models.user import User
from app.exceptions.project_exceptions import ProjectFileError

router = APIRouter()


@router.get("/{project_id}", response_model=Dict[str, List[Dict[str, Any]]])
async def list_project_files(
    project_id: int,
    path: str = "",
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """List files and directories in project"""
    try:
        files = await file_service.list_files(project_id, path)
        return {"files": files, "path": path}
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list files: {str(e)}"
        )


@router.get("/{project_id}/content")
async def get_file_content(
    project_id: int,
    path: str,
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Get file content"""
    try:
        if not path.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="File path is required"
            )
        
        content = await file_service.get_file_content(project_id, path)
        
        # Get file info
        mime_type, _ = mimetypes.guess_type(path)
        
        return {
            "content": content,
            "path": path,
            "mime_type": mime_type,
            "encoding": "utf-8"
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get file content: {str(e)}"
        )


@router.put("/{project_id}/content")
async def save_file_content(
    project_id: int,
    file_data: Dict[str, str],
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Save file content"""
    try:
        path = file_data.get("path")
        content = file_data.get("content", "")
        
        if not path:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="File path is required"
            )
        
        await file_service.save_file_content(project_id, path, content)
        
        return {
            "message": "File saved successfully",
            "path": path,
            "size": len(content.encode('utf-8'))
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save file: {str(e)}"
        )


@router.post("/{project_id}/create")
async def create_file(
    project_id: int,
    file_data: Dict[str, str],
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Create new file"""
    try:
        path = file_data.get("path")
        content = file_data.get("content", "")
        
        if not path:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="File path is required"
            )
        
        # Validate file name
        if not path.strip() or path.endswith('/') or path.endswith('\\'):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid file name"
            )
        
        await file_service.create_file(project_id, path, content)
        
        return {
            "message": "File created successfully",
            "path": path,
            "size": len(content.encode('utf-8'))
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create file: {str(e)}"
        )


@router.delete("/{project_id}")
async def delete_file(
    project_id: int,
    path: str,
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Delete file or directory"""
    try:
        if not path.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="File path is required"
            )
        
        await file_service.delete_file(project_id, path)
        
        return {
            "message": "File deleted successfully",
            "path": path
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete file: {str(e)}"
        )


@router.post("/{project_id}/directory")
async def create_directory(
    project_id: int,
    dir_data: Dict[str, str],
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Create new directory"""
    try:
        path = dir_data.get("path")
        
        if not path:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Directory path is required"
            )
        
        # Validate directory name
        if not path.strip() or '..' in path:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid directory name"
            )
        
        await file_service.create_directory(project_id, path)
        
        return {
            "message": "Directory created successfully",
            "path": path
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create directory: {str(e)}"
        )


@router.post("/{project_id}/upload")
async def upload_files(
    project_id: int,
    file: UploadFile = File(...),
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Upload files (ZIP archive)"""
    try:
        # Validate file type
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No file provided"
            )
        
        if not file.filename.lower().endswith('.zip'):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Only ZIP files are supported"
            )
        
        result = await file_service.upload_files(project_id, file)
        
        return {
            "message": result["message"],
            "extracted_files": result.get("extracted_files", []),
            "total_files": result.get("total_files", 0),
            "filename": file.filename
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload files: {str(e)}"
        )


@router.post("/{project_id}/move")
async def move_file(
    project_id: int,
    move_data: Dict[str, str],
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Move or rename file/directory"""
    try:
        source_path = move_data.get("source_path")
        dest_path = move_data.get("dest_path")
        
        if not source_path or not dest_path:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Both source_path and dest_path are required"
            )
        
        await file_service.move_file(project_id, source_path, dest_path)
        
        return {
            "message": "File moved successfully",
            "source_path": source_path,
            "dest_path": dest_path
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to move file: {str(e)}"
        )


@router.post("/{project_id}/copy")
async def copy_file(
    project_id: int,
    copy_data: Dict[str, str],
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Copy file or directory"""
    try:
        source_path = copy_data.get("source_path")
        dest_path = copy_data.get("dest_path")
        
        if not source_path or not dest_path:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Both source_path and dest_path are required"
            )
        
        await file_service.copy_file(project_id, source_path, dest_path)
        
        return {
            "message": "File copied successfully",
            "source_path": source_path,
            "dest_path": dest_path
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to copy file: {str(e)}"
        )


@router.get("/{project_id}/search")
async def search_files(
    project_id: int,
    query: str,
    file_type: str = "all",  # all, files, directories
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Search files and directories in project"""
    try:
        if not query.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Search query is required"
            )
        
        # Get all files in project
        all_files = await file_service.list_files(project_id, "")
        
        # Filter by search query
        search_results = []
        query_lower = query.lower()
        
        for file in all_files:
            if query_lower in file["name"].lower():
                if file_type == "all" or file["type"] == file_type:
                    search_results.append(file)
        
        return {
            "query": query,
            "file_type": file_type,
            "results": search_results,
            "total_results": len(search_results)
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to search files: {str(e)}"
        )


@router.get("/{project_id}/tree")
async def get_file_tree(
    project_id: int,
    max_depth: int = 3,
    file_service: FileService = Depends(get_file_service),
    current_user: User = Depends(get_current_user),
    _: bool = Depends(validate_project_ownership)
):
    """Get project file tree structure"""
    try:
        if max_depth < 1:
            max_depth = 1
        elif max_depth > 10:
            max_depth = 10
        
        async def build_tree(path: str = "", depth: int = 0):
            if depth >= max_depth:
                return []
            
            files = await file_service.list_files(project_id, path)
            tree = []
            
            for file in files:
                if file["type"] == "directory":
                    children = await build_tree(file["path"], depth + 1)
                    tree.append({
                        **file,
                        "children": children
                    })
                else:
                    tree.append(file)
            
            return tree
        
        tree = await build_tree()
        
        return {
            "tree": tree,
            "max_depth": max_depth,
            "project_id": project_id
        }
    except ProjectFileError as e:
        raise e.to_http_exception()
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get file tree: {str(e)}"
        )