from typing import Any, Dict, Optional
from fastapi import status
from .base import BaseAPIException


class AuthError(BaseAPIException):
    """Base authentication error"""
    
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            message=message,
            status_code=status.HTTP_401_UNAUTHORIZED,
            details=details
        )


class InvalidCredentialsError(AuthError):
    """Invalid credentials error"""
    
    def __init__(self, message: str = "Invalid email or password"):
        super().__init__(
            message=message,
            details={"error_type": "invalid_credentials"}
        )


class TokenExpiredError(AuthError):
    """Token expired error"""
    
    def __init__(self, message: str = "Token has expired"):
        super().__init__(
            message=message,
            details={"error_type": "token_expired"}
        )


class TokenInvalidError(AuthError):
    """Token invalid error"""
    
    def __init__(self, message: str = "Invalid token"):
        super().__init__(
            message=message,
            details={"error_type": "token_invalid"}
        )


class TokenBlacklistedError(AuthError):
    """Token blacklisted error"""
    
    def __init__(self, message: str = "Token has been blacklisted"):
        super().__init__(
            message=message,
            details={"error_type": "token_blacklisted"}
        )


class UserNotFoundError(AuthError):
    """User not found error"""
    
    def __init__(self, identifier: str):
        super().__init__(
            message=f"User not found: {identifier}",
            details={"error_type": "user_not_found", "identifier": identifier}
        )
        self.status_code = status.HTTP_404_NOT_FOUND


class UserInactiveError(AuthError):
    """User inactive error"""
    
    def __init__(self, user_id: int):
        super().__init__(
            message="User account is inactive",
            details={"error_type": "user_inactive", "user_id": user_id}
        )
        self.status_code = status.HTTP_403_FORBIDDEN


class UserAlreadyExistsError(AuthError):
    """User already exists error"""
    
    def __init__(self, field: str, value: str):
        super().__init__(
            message=f"User with {field} '{value}' already exists",
            details={"error_type": "user_already_exists", "field": field, "value": value}
        )
        self.status_code = status.HTTP_409_CONFLICT


class InsufficientPermissionsError(AuthError):
    """Insufficient permissions error"""
    
    def __init__(self, required_permission: str, user_id: Optional[int] = None):
        details = {
            "error_type": "insufficient_permissions",
            "required_permission": required_permission
        }
        
        if user_id:
            details["user_id"] = user_id
        
        super().__init__(
            message=f"Insufficient permissions. Required: {required_permission}",
            details=details
        )
        self.status_code = status.HTTP_403_FORBIDDEN


class PasswordValidationError(AuthError):
    """Password validation error"""
    
    def __init__(self, reason: str):
        super().__init__(
            message=f"Password validation failed: {reason}",
            details={"error_type": "password_validation_error", "reason": reason}
        )
        self.status_code = status.HTTP_422_UNPROCESSABLE_ENTITY


class EmailValidationError(AuthError):
    """Email validation error"""
    
    def __init__(self, email: str, reason: str):
        super().__init__(
            message=f"Email validation failed: {reason}",
            details={"error_type": "email_validation_error", "email": email, "reason": reason}
        )
        self.status_code = status.HTTP_422_UNPROCESSABLE_ENTITY


class AccountLockedError(AuthError):
    """Account locked error"""
    
    def __init__(self, user_id: int, unlock_time: Optional[str] = None):
        details = {
            "error_type": "account_locked",
            "user_id": user_id
        }
        
        if unlock_time:
            details["unlock_time"] = unlock_time
        
        message = "Account is temporarily locked due to too many failed login attempts"
        if unlock_time:
            message += f". Try again at {unlock_time}"
        
        super().__init__(
            message=message,
            details=details
        )
        self.status_code = status.HTTP_423_LOCKED


class SessionExpiredError(AuthError):
    """Session expired error"""
    
    def __init__(self, session_id: str):
        super().__init__(
            message="Session has expired",
            details={"error_type": "session_expired", "session_id": session_id}
        )


class TwoFactorRequiredError(AuthError):
    """Two-factor authentication required error"""
    
    def __init__(self, user_id: int):
        super().__init__(
            message="Two-factor authentication is required",
            details={"error_type": "two_factor_required", "user_id": user_id}
        )
        self.status_code = status.HTTP_202_ACCEPTED


class InvalidTwoFactorCodeError(AuthError):
    """Invalid two-factor code error"""
    
    def __init__(self, user_id: int):
        super().__init__(
            message="Invalid two-factor authentication code",
            details={"error_type": "invalid_two_factor_code", "user_id": user_id}
        )