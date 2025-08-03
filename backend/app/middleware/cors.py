"""
CORS Middleware
Handles Cross-Origin Resource Sharing configuration
"""

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response as StarletteResponse
from typing import List
import re

from app.core.config import settings


class CORSMiddleware(BaseHTTPMiddleware):
    """Custom CORS middleware with advanced configuration"""
    
    def __init__(
        self,
        app,
        allow_origins: List[str] = None,
        allow_methods: List[str] = None,
        allow_headers: List[str] = None,
        allow_credentials: bool = True,
        expose_headers: List[str] = None,
        max_age: int = 86400
    ):
        super().__init__(app)
        
        # Default allowed origins
        self.allow_origins = allow_origins or [
            "http://localhost:3000",
            "http://localhost:3001", 
            "http://127.0.0.1:3000",
            "http://127.0.0.1:3001"
        ]
        
        # Default allowed methods
        self.allow_methods = allow_methods or [
            "GET", "POST", "PUT", "DELETE", "OPTIONS", "HEAD", "PATCH"
        ]
        
        # Default allowed headers
        self.allow_headers = allow_headers or [
            "Accept",
            "Accept-Language",
            "Content-Language",
            "Content-Type",
            "Authorization",
            "X-Requested-With",
            "X-CSRF-Token",
            "Cache-Control",
            "Pragma"
        ]
        
        # Default exposed headers
        self.expose_headers = expose_headers or [
            "Content-Length",
            "Content-Type",
            "X-Total-Count",
            "X-Process-Time"
        ]
        
        self.allow_credentials = allow_credentials
        self.max_age = max_age
        
        # Compile origin patterns for wildcard matching
        self.origin_patterns = []
        for origin in self.allow_origins:
            if "*" in origin:
                pattern = origin.replace("*", ".*")
                self.origin_patterns.append(re.compile(f"^{pattern}$"))

    async def dispatch(self, request: Request, call_next):
        """Process CORS for incoming requests"""
        origin = request.headers.get("origin")
        
        # Handle preflight requests
        if request.method == "OPTIONS":
            return self._handle_preflight(request, origin)
        
        # Process actual request
        response = await call_next(request)
        
        # Add CORS headers to response
        self._add_cors_headers(response, origin)
        
        return response

    def _handle_preflight(self, request: Request, origin: str) -> StarletteResponse:
        """Handle CORS preflight requests"""
        response = StarletteResponse()
        
        # Check if origin is allowed
        if not self._is_origin_allowed(origin):
            return response
        
        # Add CORS headers for preflight
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Methods"] = ", ".join(self.allow_methods)
        response.headers["Access-Control-Allow-Headers"] = ", ".join(self.allow_headers)
        response.headers["Access-Control-Max-Age"] = str(self.max_age)
        
        if self.allow_credentials:
            response.headers["Access-Control-Allow-Credentials"] = "true"
        
        return response

    def _add_cors_headers(self, response: Response, origin: str):
        """Add CORS headers to actual response"""
        if not self._is_origin_allowed(origin):
            return
        
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Expose-Headers"] = ", ".join(self.expose_headers)
        
        if self.allow_credentials:
            response.headers["Access-Control-Allow-Credentials"] = "true"

    def _is_origin_allowed(self, origin: str) -> bool:
        """Check if origin is allowed"""
        if not origin:
            return False
        
        # Check exact matches
        if origin in self.allow_origins:
            return True
        
        # Check wildcard patterns
        for pattern in self.origin_patterns:
            if pattern.match(origin):
                return True
        
        # Check for wildcard '*'
        if "*" in self.allow_origins:
            return True
        
        return False


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware to add security headers"""
    
    def __init__(self, app):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        
        # Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        
        # Remove server header for security
        if "server" in response.headers:
            del response.headers["server"]
        
        return response


def get_cors_middleware():
    """Get configured CORS middleware"""
    # In production, you might want to read these from environment variables
    allowed_origins = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001"
    ]
    
    # Add production origins if available
    if hasattr(settings, 'FRONTEND_URL') and settings.FRONTEND_URL:
        allowed_origins.append(settings.FRONTEND_URL)
    
    return CORSMiddleware(
        app=None,  # Will be set by FastAPI
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "HEAD", "PATCH"],
        allow_headers=[
            "Accept",
            "Accept-Language", 
            "Content-Language",
            "Content-Type",
            "Authorization",
            "X-Requested-With",
            "X-CSRF-Token",
            "Cache-Control",
            "Pragma"
        ]
    )