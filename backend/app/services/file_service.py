from typing import List, Dict, Any
from sqlalchemy.orm import Session
from pathlib import Path
import aiofiles
import zipfile
import tempfile
import shutil
import os
import mimetypes

from app.models.project import Project
from app.core.config import settings
from app.exceptions.project_exceptions import ProjectNotFoundError, ProjectFileError


class FileService:
    def __init__(self, db: Session):
        self.db = db

    async def get_project_path(self, project_id: int) -> Path:
        """Get project directory path"""
        project = self.db.query(Project).filter(
            Project.id == project_id, 
            Project.is_active == True
        ).first()
        
        if not project:
            raise ProjectNotFoundError(project_id)
        
        return Path(project.path)

    async def list_files(self, project_id: int, relative_path: str = "") -> List[Dict[str, Any]]:
        """List files and directories in project"""
        project_path = await self.get_project_path(project_id)
        target_path = project_path / relative_path if relative_path else project_path
        
        if not target_path.exists():
            raise ProjectFileError(project_id, relative_path, "list", "Path does not exist")
        
        if not target_path.is_dir():
            raise ProjectFileError(project_id, relative_path, "list", "Path is not a directory")
        
        files = []
        try:
            for item in target_path.iterdir():
                try:
                    stat = item.stat()
                    
                    # Get file type and icon
                    file_type = "directory" if item.is_dir() else "file"
                    icon = self._get_file_icon(item)
                    mime_type = None
                    
                    if item.is_file():
                        mime_type, _ = mimetypes.guess_type(str(item))
                    
                    files.append({
                        "name": item.name,
                        "path": str(item.relative_to(project_path)),
                        "type": file_type,
                        "size": stat.st_size if item.is_file() else None,
                        "modified": stat.st_mtime,
                        "extension": item.suffix if item.is_file() else None,
                        "mime_type": mime_type,
                        "icon": icon,
                        "is_hidden": item.name.startswith('.'),
                        "permissions": oct(stat.st_mode)[-3:]
                    })
                except (OSError, PermissionError) as e:
                    # Skip files we can't access
                    continue
        except PermissionError:
            raise ProjectFileError(project_id, relative_path, "list", "Permission denied")
        
        # Sort: directories first, then files, both alphabetically
        files.sort(key=lambda x: (x["type"] == "file", x["name"].lower()))
        return files

    async def get_file_content(self, project_id: int, relative_path: str) -> str:
        """Get file content"""
        project_path = await self.get_project_path(project_id)
        file_path = project_path / relative_path
        
        if not file_path.exists():
            raise ProjectFileError(project_id, relative_path, "read", "File does not exist")
        
        if not file_path.is_file():
            raise ProjectFileError(project_id, relative_path, "read", "Path is not a file")
        
        # Check file size (limit to 10MB)
        if file_path.stat().st_size > 10 * 1024 * 1024:
            raise ProjectFileError(project_id, relative_path, "read", "File too large to display (max 10MB)")
        
        # Check if file is binary
        if self._is_binary_file(file_path):
            raise ProjectFileError(project_id, relative_path, "read", "Cannot display binary file")
        
        try:
            async with aiofiles.open(file_path, 'r', encoding='utf-8') as f:
                return await f.read()
        except UnicodeDecodeError:
            # Try with different encodings
            for encoding in ['latin-1', 'cp1252', 'iso-8859-1']:
                try:
                    async with aiofiles.open(file_path, 'r', encoding=encoding) as f:
                        content = await f.read()
                        # Try to decode as UTF-8 for display
                        return content.encode(encoding).decode('utf-8', errors='replace')
                except (UnicodeDecodeError, UnicodeEncodeError):
                    continue
            
            raise ProjectFileError(project_id, relative_path, "read", "Unable to decode file content")
        except Exception as e:
            raise ProjectFileError(project_id, relative_path, "read", str(e))

    async def save_file_content(self, project_id: int, relative_path: str, content: str):
        """Save file content"""
        project_path = await self.get_project_path(project_id)
        file_path = project_path / relative_path
        
        # Validate path is within project directory
        try:
            file_path.resolve().relative_to(project_path.resolve())
        except ValueError:
            raise ProjectFileError(project_id, relative_path, "save", "Path outside project directory")
        
        # Create parent directories if they don't exist
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
                await f.write(content)
        except Exception as e:
            raise ProjectFileError(project_id, relative_path, "save", str(e))

    async def create_file(self, project_id: int, relative_path: str, content: str = ""):
        """Create new file"""
        project_path = await self.get_project_path(project_id)
        file_path = project_path / relative_path
        
        # Validate path
        try:
            file_path.resolve().relative_to(project_path.resolve())
        except ValueError:
            raise ProjectFileError(project_id, relative_path, "create", "Path outside project directory")
        
        if file_path.exists():
            raise ProjectFileError(project_id, relative_path, "create", "File already exists")
        
        # Create parent directories if they don't exist
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            async with aiofiles.open(file_path, 'w', encoding='utf-8') as f:
                await f.write(content)
        except Exception as e:
            raise ProjectFileError(project_id, relative_path, "create", str(e))

    async def delete_file(self, project_id: int, relative_path: str):
        """Delete file or directory"""
        project_path = await self.get_project_path(project_id)
        target_path = project_path / relative_path
        
        if not target_path.exists():
            raise ProjectFileError(project_id, relative_path, "delete", "Path does not exist")
        
        # Prevent deleting the project root
        if target_path.resolve() == project_path.resolve():
            raise ProjectFileError(project_id, relative_path, "delete", "Cannot delete project root directory")
        
        # Validate path is within project directory
        try:
            target_path.resolve().relative_to(project_path.resolve())
        except ValueError:
            raise ProjectFileError(project_id, relative_path, "delete", "Path outside project directory")
        
        try:
            if target_path.is_file():
                target_path.unlink()
            elif target_path.is_dir():
                shutil.rmtree(target_path)
        except Exception as e:
            raise ProjectFileError(project_id, relative_path, "delete", str(e))

    async def create_directory(self, project_id: int, relative_path: str):
        """Create new directory"""
        project_path = await self.get_project_path(project_id)
        dir_path = project_path / relative_path
        
        # Validate path
        try:
            dir_path.resolve().relative_to(project_path.resolve())
        except ValueError:
            raise ProjectFileError(project_id, relative_path, "create_directory", "Path outside project directory")
        
        if dir_path.exists():
            raise ProjectFileError(project_id, relative_path, "create_directory", "Directory already exists")
        
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            raise ProjectFileError(project_id, relative_path, "create_directory", str(e))

    async def upload_files(self, project_id: int, uploaded_file) -> Dict[str, Any]:
        """Upload and extract ZIP file"""
        project_path = await self.get_project_path(project_id)
        
        # Validate file type
        if not uploaded_file.filename.endswith('.zip'):
            raise ProjectFileError(project_id, uploaded_file.filename, "upload", "Only ZIP files are supported")
        
        # Check file size (limit to 100MB)
        content = await uploaded_file.read()
        if len(content) > 100 * 1024 * 1024:
            raise ProjectFileError(project_id, uploaded_file.filename, "upload", "File too large (max 100MB)")
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp_file:
            tmp_file.write(content)
            tmp_path = tmp_file.name
        
        try:
            # Validate and extract ZIP
            with zipfile.ZipFile(tmp_path, 'r') as zip_ref:
                # Security check: prevent path traversal and zip bombs
                total_size = 0
                for member in zip_ref.namelist():
                    # Check for path traversal
                    if os.path.isabs(member) or ".." in member or member.startswith('/'):
                        raise ProjectFileError(project_id, member, "upload", f"Unsafe path in archive: {member}")
                    
                    # Check file size to prevent zip bombs
                    info = zip_ref.getinfo(member)
                    total_size += info.file_size
                    if total_size > 500 * 1024 * 1024:  # 500MB limit
                        raise ProjectFileError(project_id, uploaded_file.filename, "upload", "Archive too large when extracted")
                
                # Extract files
                extracted_files = []
                for member in zip_ref.namelist():
                    if not member.endswith('/'):  # Skip directories
                        zip_ref.extract(member, project_path)
                        extracted_files.append(member)
                
                return {
                    "message": "Files uploaded and extracted successfully",
                    "extracted_files": extracted_files,
                    "total_files": len(extracted_files)
                }
            
        except zipfile.BadZipFile:
            raise ProjectFileError(project_id, uploaded_file.filename, "upload", "Invalid ZIP file")
        except Exception as e:
            raise ProjectFileError(project_id, uploaded_file.filename, "upload", str(e))
        finally:
            # Clean up temporary file
            try:
                os.unlink(tmp_path)
            except:
                pass

    async def move_file(self, project_id: int, source_path: str, dest_path: str):
        """Move/rename file or directory"""
        project_path = await self.get_project_path(project_id)
        source = project_path / source_path
        dest = project_path / dest_path
        
        if not source.exists():
            raise ProjectFileError(project_id, source_path, "move", "Source path does not exist")
        
        if dest.exists():
            raise ProjectFileError(project_id, dest_path, "move", "Destination already exists")
        
        # Validate paths are within project directory
        try:
            source.resolve().relative_to(project_path.resolve())
            dest.resolve().relative_to(project_path.resolve())
        except ValueError:
            raise ProjectFileError(project_id, source_path, "move", "Path outside project directory")
        
        try:
            source.rename(dest)
        except Exception as e:
            raise ProjectFileError(project_id, source_path, "move", str(e))

    async def copy_file(self, project_id: int, source_path: str, dest_path: str):
        """Copy file or directory"""
        project_path = await self.get_project_path(project_id)
        source = project_path / source_path
        dest = project_path / dest_path
        
        if not source.exists():
            raise ProjectFileError(project_id, source_path, "copy", "Source path does not exist")
        
        if dest.exists():
            raise ProjectFileError(project_id, dest_path, "copy", "Destination already exists")
        
        # Validate paths
        try:
            source.resolve().relative_to(project_path.resolve())
            dest.resolve().relative_to(project_path.resolve())
        except ValueError:
            raise ProjectFileError(project_id, source_path, "copy", "Path outside project directory")
        
        try:
            if source.is_file():
                shutil.copy2(source, dest)
            elif source.is_dir():
                shutil.copytree(source, dest)
        except Exception as e:
            raise ProjectFileError(project_id, source_path, "copy", str(e))

    # Private helper methods
    def _get_file_icon(self, path: Path) -> str:
        """Get appropriate icon for file type"""
        if path.is_dir():
            return "📁"
        
        extension = path.suffix.lower()
        name = path.name.lower()
        
        icon_map = {
            # Python
            '.py': '🐍',
            '.pyx': '🐍',
            '.pyw': '🐍',
            
            # Web
            '.js': '📜',
            '.jsx': '⚛️',
            '.ts': '📘',
            '.tsx': '⚛️',
            '.html': '🌐',
            '.htm': '🌐',
            '.css': '🎨',
            '.scss': '🎨',
            '.sass': '🎨',
            '.less': '🎨',
            
            # Data
            '.json': '📋',
            '.xml': '📄',
            '.yaml': '⚙️',
            '.yml': '⚙️',
            '.csv': '📊',
            '.sql': '🗃️',
            
            # Documentation
            '.md': '📝',
            '.txt': '📄',
            '.rst': '📝',
            
            # Config
            '.ini': '⚙️',
            '.cfg': '⚙️',
            '.conf': '⚙️',
            '.env': '🔐',
            
            # Images
            '.png': '🖼️',
            '.jpg': '🖼️',
            '.jpeg': '🖼️',
            '.gif': '🖼️',
            '.svg': '🖼️',
            '.ico': '🖼️',
            
            # Archives
            '.zip': '📦',
            '.tar': '📦',
            '.gz': '📦',
            '.rar': '📦',
            
            # Other
            '.log': '📊',
            '.lock': '🔒',
        }
        
        # Special file names
        name_map = {
            'dockerfile': '🐳',
            'makefile': '🔨',
            'readme.md': '📖',
            'license': '📜',
            'requirements.txt': '📦',
            'package.json': '📦',
            'pyproject.toml': '📦',
            'setup.py': '📦',
            '.gitignore': '🚫',
            '.dockerignore': '🚫',
        }
        
        return name_map.get(name) or icon_map.get(extension) or '📄'

    def _is_binary_file(self, file_path: Path) -> bool:
        """Check if file is binary"""
        try:
            with open(file_path, 'rb') as f:
                chunk = f.read(1024)
                return b'\x00' in chunk
        except:
            return True