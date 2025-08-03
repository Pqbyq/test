"""
Rate Limiting Middleware
Implements rate limiting to prevent abuse and ensure fair usage
"""

import time
import asyncio
from typing import Dict, Tuple, Optional
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
import redis
import hashlib

from app.core.config import settings


class InMemoryRateLimiter:
    """In-memory rate limiter for development/fallback"""
    
    def __init__(self):
        self.requests: Dict[str, list] = {}
        self.cleanup_interval = 60  # seconds
        self.last_cleanup = time.time()

    async def is_allowed(self, key: str, limit: int, window: int) -> Tuple[bool, Dict[str, int]]:
        """Check if request is allowed under rate limit"""
        current_time = time.time()
        
        # Cleanup old entries periodically
        if current_time - self.last_cleanup > self.cleanup_interval:
            await self._cleanup_old_entries(current_time)
            self.last_cleanup = current_time
        
        # Get or create request list for this key
        if key not in self.requests:
            self.requests[key] = []
        
        # Remove requests outside the window
        cutoff_time = current_time - window
        self.requests[key] = [req_time for req_time in self.requests[key] if req_time > cutoff_time]
        
        # Check if limit exceeded
        current_count = len(self.requests[key])
        
        if current_count >= limit:
            # Calculate reset time
            oldest_request = min(self.requests[key]) if self.requests[key] else current_time
            reset_time = int(oldest_request + window)
            
            return False, {
                "limit": limit,
                "remaining": 0,
                "reset": reset_time,
                "retry_after": int(reset_time - current_time)
            }
        
        # Add current request
        self.requests[key].append(current_time)
        
        return True, {
            "limit": limit,
            "remaining": limit - current_count - 1,
            "reset": int(current_time + window),
            "retry_after": 0
        }

    async def _cleanup_old_entries(self, current_time: float):
        """Remove old entries to prevent memory leaks"""
        for key in list(self.requests.keys()):
            # Remove entries older than 1 hour
            cutoff = current_time - 3600
            self.requests[key] = [req_time for req_time in self.requests[key] if req_time > cutoff]
            
            # Remove empty lists
            if not self.requests[key]:
                del self.requests[key]


class RedisRateLimiter:
    """Redis-based rate limiter for production"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client

    async def is_allowed(self, key: str, limit: int, window: int) -> Tuple[bool, Dict[str, int]]:
        """Check if request is allowed using Redis sliding window"""
        current_time = time.time()
        pipeline = self.redis.pipeline()
        
        try:
            # Use sliding window log algorithm
            window_start = current_time - window
            
            # Remove old entries
            pipeline.zremrangebyscore(key, 0, window_start)
            
            # Count current requests
            pipeline.zcard(key)
            
            # Add current request
            pipeline.zadd(key, {str(current_time): current_time})
            
            # Set expiration
            pipeline.expire(key, window + 1)
            
            # Execute pipeline
            results = pipeline.execute()
            current_count = results[1]  # Count after cleanup
            
            if current_count >= limit:
                # Get oldest request for reset calculation
                oldest_requests = self.redis.zrange(key, 0, 0, withscores=True)
                oldest_time = oldest_requests[0][1] if oldest_requests else current_time
                reset_time = int(oldest_time + window)
                
                # Remove the request we just added since it's not allowed
                self.redis.zrem(key, str(current_time))
                
                return False, {
                    "limit": limit,
                    "remaining": 0,
                    "reset": reset_time,
                    "retry_after": int(reset_time - current_time)
                }
            
            return True, {
                "limit": limit,
                "remaining": limit - current_count - 1,
                "reset": int(current_time + window),
                "retry_after": 0
            }
            
        except redis.RedisError:
            # Fallback to allowing request if Redis is down
            return True, {
                "limit": limit,
                "remaining": limit - 1,
                "reset": int(current_time + window),
                "retry_after": 0
            }


class RateLimitingMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware with different limits for different endpoints"""
    
    def __init__(self, app, redis_client: Optional[redis.Redis] = None):
        super().__init__(app)
        
        # Initialize rate limiter
        if redis_client:
            self.limiter = RedisRateLimiter(redis_client)
        else:
            self.limiter = InMemoryRateLimiter()
        
        # Rate limit configurations
        self.rate_limits = {
            # Authentication endpoints - stricter limits
            "auth": {"limit": 5, "window": 300},  # 5 requests per 5 minutes
            
            # API endpoints - moderate limits  
            "api": {"limit": 100, "window": 3600},  # 100 requests per hour
            
            # File operations - stricter due to resource usage
            "files": {"limit": 50, "window": 3600},  # 50 requests per hour
            
            # Default for other endpoints
            "default": {"limit": 200, "window": 3600}  # 200 requests per hour
        }
        
        # Paths that should be excluded from rate limiting
        self.excluded_paths = {
            "/health",
            "/docs",
            "/redoc",
            "/openapi.json"
        }

    async def dispatch(self, request: Request, call_next):
        """Apply rate limiting to requests"""
        
        # Skip rate limiting for excluded paths
        if self._is_excluded_path(request.url.path):
            return await call_next(request)
        
        # Get client identifier
        client_id = self._get_client_identifier(request)
        
        # Determine rate limit category
        category = self._get_rate_limit_category(request.url.path)
        rate_config = self.rate_limits.get(category, self.rate_limits["default"])
        
        # Create rate limit key
        rate_key = f"rate_limit:{category}:{client_id}"
        
        # Check rate limit
        allowed, info = await self.limiter.is_allowed(
            rate_key, 
            rate_config["limit"], 
            rate_config["window"]
        )
        
        if not allowed:
            # Return rate limit exceeded response
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "Rate limit exceeded",
                    "message": f"Too many requests. Limit: {info['limit']} per {rate_config['window']} seconds",
                    "retry_after": info["retry_after"]
                },
                headers={
                    "X-RateLimit-Limit": str(info["limit"]),
                    "X-RateLimit-Remaining": str(info["remaining"]),
                    "X-RateLimit-Reset": str(info["reset"]),
                    "Retry-After": str(info["retry_after"])
                }
            )
        
        # Process request
        response = await call_next(request)
        
        # Add rate limit headers to response
        response.headers["X-RateLimit-Limit"] = str(info["limit"])
        response.headers["X-RateLimit-Remaining"] = str(info["remaining"])
        response.headers["X-RateLimit-Reset"] = str(info["reset"])
        
        return response

    def _get_client_identifier(self, request: Request) -> str:
        """Get unique identifier for the client"""
        # Try to get user ID from request state (if authenticated)
        if hasattr(request.state, 'user') and request.state.user:
            return f"user:{request.state.user.id}"
        
        # Fallback to IP address
        client_ip = self._get_client_ip(request)
        
        # Hash IP for privacy (optional)
        ip_hash = hashlib.sha256(client_ip.encode()).hexdigest()[:16]
        return f"ip:{ip_hash}"

    def _get_client_ip(self, request: Request) -> str:
        """Extract client IP address"""
        # Check forwarded headers
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip
        
        return request.client.host if request.client else "unknown"

    def _get_rate_limit_category(self, path: str) -> str:
        """Determine rate limit category based on request path"""
        if path.startswith("/api/v1/auth"):
            return "auth"
        elif path.startswith("/api/v1/files"):
            return "files"
        elif path.startswith("/api/v1/"):
            return "api"
        else:
            return "default"

    def _is_excluded_path(self, path: str) -> bool:
        """Check if path should be excluded from rate limiting"""
        return path in self.excluded_paths or path.startswith("/static/")


class AdaptiveRateLimitingMiddleware(RateLimitingMiddleware):
    """Advanced rate limiting with adaptive limits based on system load"""
    
    def __init__(self, app, redis_client: Optional[redis.Redis] = None):
        super().__init__(app, redis_client)
        self.system_load_factor = 1.0
        self.last_load_check = 0
        self.load_check_interval = 60  # Check every minute

    async def dispatch(self, request: Request, call_next):
        """Apply adaptive rate limiting"""
        
        # Update system load factor periodically
        current_time = time.time()
        if current_time - self.last_load_check > self.load_check_interval:
            await self._update_system_load_factor()
            self.last_load_check = current_time
        
        # Apply base rate limiting with adaptive factors
        return await super().dispatch(request, call_next)

    async def _update_system_load_factor(self):
        """Update rate limits based on system load"""
        try:
            import psutil
            
            # Get system metrics
            cpu_percent = psutil.cpu_percent(interval=1)
            memory_percent = psutil.virtual_memory().percent
            
            # Calculate load factor (1.0 = normal, < 1.0 = reduce limits, > 1.0 = increase limits)
            if cpu_percent > 80 or memory_percent > 85:
                self.system_load_factor = 0.5  # Reduce limits by 50%
            elif cpu_percent > 60 or memory_percent > 70:
                self.system_load_factor = 0.75  # Reduce limits by 25%
            else:
                self.system_load_factor = 1.0  # Normal limits
            
            # Apply load factor to rate limits
            for category, config in self.rate_limits.items():
                base_limit = config.get("base_limit", config["limit"])
                config["base_limit"] = base_limit  # Store original
                config["limit"] = int(base_limit * self.system_load_factor)
                
        except ImportError:
            # psutil not available, keep normal limits
            self.system_load_factor = 1.0
        except Exception:
            # Error getting system metrics, be conservative
            self.system_load_factor = 0.8