"""
Logging Middleware
Handles request/response logging and monitoring
"""

import time
import logging
import json
from typing import Dict, Any
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
import uuid

from app.core.config import settings

# Configure logger
logger = logging.getLogger("python_project_manager")


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware for comprehensive request/response logging"""
    
    def __init__(self, app):
        super().__init__(app)
        self.sensitive_headers = {
            "authorization", "cookie", "x-api-key", 
            "x-auth-token", "x-access-token"
        }
        self.sensitive_paths = {
            "/auth/login", "/auth/register", "/auth/change-password"
        }

    async def dispatch(self, request: Request, call_next):
        # Generate request ID for tracing
        request_id = str(uuid.uuid4())
        start_time = time.time()
        
        # Add request ID to request state
        request.state.request_id = request_id
        
        # Log incoming request
        await self._log_request(request, request_id)
        
        # Process request
        try:
            response = await call_next(request)
            
            # Calculate processing time
            process_time = time.time() - start_time
            
            # Add timing header
            response.headers["X-Process-Time"] = str(process_time)
            response.headers["X-Request-ID"] = request_id
            
            # Log response
            await self._log_response(request, response, process_time, request_id)
            
            return response
            
        except Exception as e:
            process_time = time.time() - start_time
            
            # Log error
            await self._log_error(request, e, process_time, request_id)
            
            # Re-raise the exception
            raise

    async def _log_request(self, request: Request, request_id: str):
        """Log incoming request details"""
        try:
            # Get client info
            client_ip = self._get_client_ip(request)
            user_agent = request.headers.get("user-agent", "")
            
            # Prepare request data
            request_data = {
                "request_id": request_id,
                "method": request.method,
                "url": str(request.url),
                "path": request.url.path,
                "query_params": dict(request.query_params),
                "client_ip": client_ip,
                "user_agent": user_agent,
                "headers": self._filter_headers(dict(request.headers)),
                "timestamp": time.time()
            }
            
            # Add body for POST/PUT requests (if not sensitive)
            if request.method in ["POST", "PUT", "PATCH"]:
                if not self._is_sensitive_path(request.url.path):
                    try:
                        body = await self._get_request_body(request)
                        if body:
                            request_data["body_size"] = len(body)
                            # Don't log actual body content for security
                    except:
                        pass
            
            logger.info(
                f"Request {request_id}: {request.method} {request.url.path}",
                extra={
                    "event_type": "request",
                    "request_data": request_data
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to log request: {e}")

    async def _log_response(self, request: Request, response: Response, process_time: float, request_id: str):
        """Log response details"""
        try:
            response_data = {
                "request_id": request_id,
                "status_code": response.status_code,
                "process_time": process_time,
                "response_size": response.headers.get("content-length", "unknown"),
                "content_type": response.headers.get("content-type", "unknown")
            }
            
            # Determine log level based on status code
            if response.status_code >= 500:
                log_level = logging.ERROR
            elif response.status_code >= 400:
                log_level = logging.WARNING
            else:
                log_level = logging.INFO
            
            logger.log(
                log_level,
                f"Response {request_id}: {response.status_code} in {process_time:.3f}s",
                extra={
                    "event_type": "response",
                    "response_data": response_data
                }
            )
            
        except Exception as e:
            logger.error(f"Failed to log response: {e}")

    async def _log_error(self, request: Request, error: Exception, process_time: float, request_id: str):
        """Log error details"""
        try:
            error_data = {
                "request_id": request_id,
                "error_type": type(error).__name__,
                "error_message": str(error),
                "process_time": process_time,
                "method": request.method,
                "path": request.url.path
            }
            
            logger.error(
                f"Error {request_id}: {type(error).__name__} in {process_time:.3f}s",
                extra={
                    "event_type": "error",
                    "error_data": error_data
                },
                exc_info=True
            )
            
        except Exception as e:
            logger.error(f"Failed to log error: {e}")

    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP address"""
        # Check for forwarded headers
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        # Fallback to direct client IP
        return request.client.host if request.client else "unknown"

    def _filter_headers(self, headers: Dict[str, str]) -> Dict[str, str]:
        """Filter sensitive headers from logging"""
        filtered = {}
        for key, value in headers.items():
            if key.lower() in self.sensitive_headers:
                filtered[key] = "[REDACTED]"
            else:
                filtered[key] = value
        return filtered

    def _is_sensitive_path(self, path: str) -> bool:
        """Check if path contains sensitive data"""
        return any(sensitive in path for sensitive in self.sensitive_paths)

    async def _get_request_body(self, request: Request) -> bytes:
        """Safely get request body"""
        try:
            # This is a simplified approach - in production you might want
            # to handle different content types differently
            body = await request.body()
            return body
        except:
            return b""


class MetricsMiddleware(BaseHTTPMiddleware):
    """Middleware for collecting application metrics"""
    
    def __init__(self, app):
        super().__init__(app)
        self.request_count = 0
        self.error_count = 0
        self.total_time = 0.0

    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        self.request_count += 1
        
        try:
            response = await call_next(request)
            
            # Record metrics
            process_time = time.time() - start_time
            self.total_time += process_time
            
            # Log metrics periodically
            if self.request_count % 100 == 0:
                self._log_metrics()
            
            return response
            
        except Exception as e:
            self.error_count += 1
            raise

    def _log_metrics(self):
        """Log application metrics"""
        avg_response_time = self.total_time / self.request_count if self.request_count > 0 else 0
        
        metrics = {
            "total_requests": self.request_count,
            "total_errors": self.error_count,
            "error_rate": self.error_count / self.request_count if self.request_count > 0 else 0,
            "avg_response_time": avg_response_time
        }
        
        logger.info(
            f"Metrics update: {self.request_count} requests, {self.error_count} errors",
            extra={
                "event_type": "metrics",
                "metrics": metrics
            }
        )


def setup_logging():
    """Configure application logging"""
    # Configure root logger
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler("app.log") if hasattr(settings, 'LOG_FILE') else logging.NullHandler()
        ]
    )
    
    # Configure specific loggers
    logger = logging.getLogger("python_project_manager")
    logger.setLevel(logging.INFO)
    
    # Reduce noise from external libraries
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("docker").setLevel(logging.WARNING)
    
    return logger