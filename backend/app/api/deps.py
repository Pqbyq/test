"""
API Dependencies

Common dependencies used across API endpoints.
"""

from typing import Generator, Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import redis
from jose import JWTError

from app.core.config import settings
from app.core.database import get_db
from app.core.security import verify_token
from app.models.user import User
from app.services.auth_service import AuthService
from app.services.project_service import ProjectService
from app.services.file_service import FileService

security = HTTPBearer(auto_error=False)


# Database dependencies
def get_database() -> Generator[Session, None, None]:
    """Get database session dependency"""
    return get_db()


def get_redis() -> redis.Redis:
    """Get Redis connection dependency"""
    try:
        return redis.from_url(settings.REDIS_URL, decode_responses=True)
    except Exception:
        # Return None if Redis is not available
        return None


# Authentication dependencies
async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_database)
) -> Optional[User]:
    """Get current user (optional - returns None if not authenticated)"""
    if not credentials:
        return None
    
    try:
        payload = verify_token(credentials.credentials)
        user_id: int = payload.get("sub")
        if user_id is None:
            return None
    except JWTError:
        return None
    
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_database)
) -> User:
    """Get current authenticated user (required)"""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        payload = verify_token(credentials.credentials)
        user_id: int = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user


async def get_current_admin_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """Get current user with admin privileges"""
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required"
        )
    return current_user


# Service dependencies
def get_auth_service(
    db: Session = Depends(get_database),
    redis_client: redis.Redis = Depends(get_redis)
) -> AuthService:
    """Get authentication service"""
    return AuthService(db, redis_client)


def get_project_service(
    db: Session = Depends(get_database)
) -> ProjectService:
    """Get project service"""
    return ProjectService(db)


def get_file_service(
    db: Session = Depends(get_database)
) -> FileService:
    """Get file service"""
    return FileService(db)


# Utility dependencies
def get_pagination_params(
    skip: int = 0,
    limit: int = 100,
    max_limit: int = 1000
) -> dict:
    """Get pagination parameters with validation"""
    if limit > max_limit:
        limit = max_limit
    if skip < 0:
        skip = 0
    
    return {"skip": skip, "limit": limit}


def get_search_params(
    q: Optional[str] = None,
    sort_by: Optional[str] = None,
    sort_order: str = "asc"
) -> dict:
    """Get search and sorting parameters"""
    return {
        "search": q.strip() if q else None,
        "sort_by": sort_by,
        "sort_order": sort_order.lower() if sort_order.lower() in ["asc", "desc"] else "asc"
    }


def get_client_ip(request: Request) -> str:
    """Get client IP address from request"""
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip
    
    return request.client.host if request.client else "unknown"


# Rate limiting dependency
async def rate_limit_check(
    request: Request,
    redis_client: redis.Redis = Depends(get_redis),
    limit: int = 100,
    window: int = 3600
):
    """Rate limiting check"""
    if not redis_client:
        return  # Skip if Redis not available
    
    client_ip = get_client_ip(request)
    key = f"rate_limit:{client_ip}"
    
    try:
        current = redis_client.get(key)
        if current is None:
            redis_client.setex(key, window, 1)
        elif int(current) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again later."
            )
        else:
            redis_client.incr(key)
    except redis.RedisError:
        # Skip rate limiting if Redis error occurs
        pass


# Project ownership validation
async def validate_project_ownership(
    project_id: int,
    current_user: User = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service)
) -> bool:
    """Validate that user owns the project or is admin"""
    project = await project_service.get_project(project_id)
    
    if current_user.is_admin:
        return True
    
    if project.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have permission to access this project"
        )
    
    return True