from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from pathlib import Path
import shutil
import random

from app.models.project import Project
from app.schemas.project_schemas import ProjectCreate, ProjectUpdate
from app.services.base import BaseService
from app.core.config import settings
from app.core.docker_manager import DockerManager
from app.exceptions.project_exceptions import (
    ProjectNotFoundError, ProjectDirectoryError, 
    ProjectAlreadyExistsError, ProjectStateError
)


class ProjectService(BaseService[Project, ProjectCreate, ProjectUpdate]):
    def __init__(self, db: Session):
        super().__init__(Project, db)
        self.docker_manager = DockerManager()

    async def get_all_projects(self, user_id: Optional[int] = None) -> List[Project]:
        """Get all active projects, optionally filtered by user"""
        filters = {"is_active": True}
        if user_id:
            filters["owner_id"] = user_id
        
        return self.get_active_multi(filters=filters)

    async def get_project(self, project_id: int) -> Optional[Project]:
        """Get project by ID"""
        project = self.get_active(project_id)
        if not project:
            raise ProjectNotFoundError(project_id)
        return project

    async def create_project(self, project_data: ProjectCreate, owner_id: Optional[int] = None) -> Project:
        """Create new project with directory structure"""
        # Check if project with same name exists
        existing = self.get_by_field("name", project_data.name)
        if existing and existing.is_active:
            raise ProjectAlreadyExistsError(project_data.name)
        
        # Generate unique project path
        project_slug = project_data.name.lower().replace(" ", "_").replace("-", "_")
        project_path = Path(settings.PROJECTS_DIR) / f"project_{project_slug}_{random.randint(1000, 9999)}"
        
        try:
            # Create project directory
            project_path.mkdir(parents=True, exist_ok=True)
            
            # Create initial project files
            await self._create_initial_files(project_path, project_data)
            
            # Generate available port
            port = await self._get_available_port()
            
            # Create project in database
            project = Project(
                name=project_data.name,
                description=project_data.description,
                main_file=project_data.main_file,
                path=str(project_path),
                port=port,
                status="stopped",
                owner_id=owner_id
            )
            
            self.db.add(project)
            self.db.commit()
            self.db.refresh(project)
            
            return project
            
        except Exception as e:
            # Cleanup on failure
            if project_path.exists():
                shutil.rmtree(project_path, ignore_errors=True)
            raise ProjectDirectoryError(0, "create", str(e))

    async def update_project(self, project_id: int, project_data: ProjectUpdate) -> Optional[Project]:
        """Update project"""
        project = await self.get_project(project_id)
        
        # Update project in database
        update_data = project_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(project, field, value)
        
        self.db.commit()
        self.db.refresh(project)
        
        return project

    async def delete_project(self, project_id: int) -> bool:
        """Delete project (soft delete + cleanup)"""
        project = await self.get_project(project_id)
        
        try:
            # Stop and remove container if exists
            await self.docker_manager.remove_container(f"project_{project_id}")
        except:
            pass  # Container might not exist
        
        # Soft delete project
        self.soft_delete(id=project_id)
        
        # Optionally remove project directory
        # project_path = Path(project.path)
        # if project_path.exists():
        #     shutil.rmtree(project_path)
        
        return True

    async def start_project(self, project_id: int) -> Dict[str, Any]:
        """Start project container"""
        project = await self.get_project(project_id)
        
        if project.status == "running":
            raise ProjectStateError(project_id, "running", "stopped", "start")
        
        container_name = f"project_{project_id}"
        
        try:
            # Try to start existing container
            result = await self.docker_manager.start_container(container_name)
        except:
            # Create new container if doesn't exist
            await self.docker_manager.create_project_container(
                project_id, project.name, project.path
            )
            result = await self.docker_manager.start_container(container_name)
        
        # Update project status
        project.status = "running"
        self.db.commit()
        
        return result

    async def stop_project(self, project_id: int) -> Dict[str, Any]:
        """Stop project container"""
        project = await self.get_project(project_id)
        
        if project.status != "running":
            raise ProjectStateError(project_id, project.status, "running", "stop")
        
        container_name = f"project_{project_id}"
        result = await self.docker_manager.stop_container(container_name)
        
        # Update project status
        project.status = "stopped"
        self.db.commit()
        
        return result

    async def restart_project(self, project_id: int) -> Dict[str, Any]:
        """Restart project container"""
        project = await self.get_project(project_id)
        
        container_name = f"project_{project_id}"
        result = await self.docker_manager.restart_container(container_name)
        
        # Update project status
        project.status = "running"
        self.db.commit()
        
        return result

    async def build_project(self, project_id: int) -> Dict[str, Any]:
        """Build project Docker image"""
        project = await self.get_project(project_id)
        
        container_name = f"project_{project_id}"
        
        # Remove existing container and create new one
        try:
            await self.docker_manager.remove_container(container_name)
        except:
            pass
        
        result = await self.docker_manager.create_project_container(
            project_id, project.name, project.path
        )
        
        return result

    async def get_project_status(self, project_id: int) -> Dict[str, Any]:
        """Get project container status and stats"""
        await self.get_project(project_id)  # Verify project exists
        
        container_name = f"project_{project_id}"
        status = await self.docker_manager.get_container_status(container_name)
        
        # Update project status in database
        if status.get("status") in ["running", "stopped", "exited"]:
            project = self.get(project_id)
            if project:
                project.status = status["status"]
                self.db.commit()
        
        return status

    async def get_project_logs(self, project_id: int, tail: int = 100) -> List[str]:
        """Get project container logs"""
        await self.get_project(project_id)  # Verify project exists
        
        container_name = f"project_{project_id}"
        return await self.docker_manager.get_logs(container_name, tail)

    async def execute_command(self, project_id: int, command: str) -> Dict[str, Any]:
        """Execute command in project container"""
        await self.get_project(project_id)  # Verify project exists
        
        container_name = f"project_{project_id}"
        return await self.docker_manager.exec_command(container_name, command)

    async def get_user_projects(self, user_id: int) -> List[Project]:
        """Get projects owned by specific user"""
        return self.get_active_multi(filters={"owner_id": user_id})

    async def get_project_stats(self) -> Dict[str, int]:
        """Get project statistics"""
        total = self.count({"is_active": True})
        running = self.count({"is_active": True, "status": "running"})
        stopped = self.count({"is_active": True, "status": "stopped"})
        error = self.count({"is_active": True, "status": "error"})
        
        return {
            "total": total,
            "running": running,
            "stopped": stopped,
            "error": error
        }

    # Private helper methods
    async def _create_initial_files(self, project_path: Path, project_data: ProjectCreate):
        """Create initial project files"""
        # Create main.py file
        main_file_path = project_path / project_data.main_file
        main_content = '''#!/usr/bin/env python3
"""
Python Project Manager - Generated Project
Project: {name}
Description: {description}
"""

import time
from datetime import datetime

def main():
    print(f"🐍 Project '{project_name}' started at {{datetime.now()}}")
    print("=" * 50)
    
    # Your code here
    print("Hello from Python Project Manager!")
    
    # Example: Simple loop
    for i in range(5):
        print(f"Step {{i + 1}}: Working...")
        time.sleep(1)
    
    print("✅ Project execution completed!")

if __name__ == "__main__":
    main()
'''.format(
    name=project_data.name,
    description=project_data.description or "Generated project",
    project_name=project_data.name
)
        
        main_file_path.write_text(main_content)
        
        # Create requirements.txt
        requirements_path = project_path / "requirements.txt"
        requirements_content = """# Project dependencies
# Add your Python packages here
# Example:
# requests==2.31.0
# pandas==2.0.3
# numpy==1.24.3
"""
        requirements_path.write_text(requirements_content)
        
        # Create README.md
        readme_path = project_path / "README.md"
        readme_content = f"""# {project_data.name}

{project_data.description or "Python project created with Python Project Manager"}

## Description

This project was automatically generated by Python Project Manager.

## Usage

```bash
python {project_data.main_file}
```

## Requirements

Install dependencies:
```bash
pip install -r requirements.txt
```

## Project Structure

```
{project_data.name.lower().replace(' ', '_')}/
├── {project_data.main_file}     # Main application file
├── requirements.txt              # Python dependencies
└── README.md                    # This file
```

---
Generated by Python Project Manager
"""
        readme_path.write_text(readme_content)

    async def _get_available_port(self) -> int:
        """Get next available port for project"""