"""
Common Type Definitions

Provides shared Pydantic models and types used across the enterprise module,
including error responses, health checks, and utility types.

Requirements: 22.3, 22.7
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EnterpriseErrorResponse(BaseModel):
    """
    Standard error response format for enterprise API endpoints.
    
    This model provides a consistent error response structure across
    all enterprise endpoints, including error codes, messages, and
    optional details for debugging.
    
    Attributes:
        error: Error code (e.g., "auth_error", "rate_limit_exceeded")
        message: Human-readable error message
        details: Additional context about the error (optional)
        request_id: Request ID for tracing (optional)
        retry_after: Seconds until retry is allowed (for rate limits)
    
    Requirements: 22.3
    """
    error: str = Field(
        ...,
        description="Error code (e.g., 'auth_error', 'rate_limit_exceeded')"
    )
    message: str = Field(
        ...,
        description="Human-readable error message"
    )
    details: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional context about the error"
    )
    request_id: Optional[str] = Field(
        default=None,
        description="Request ID for tracing"
    )
    retry_after: Optional[int] = Field(
        default=None,
        description="Seconds until retry is allowed (for rate limits)"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "error": "auth_error",
                    "message": "Invalid or expired token",
                    "details": None,
                    "request_id": "req-abc-123",
                    "retry_after": None
                },
                {
                    "error": "rate_limit_exceeded",
                    "message": "Rate limit exceeded. Please retry after the specified time.",
                    "details": {"limit": 100, "remaining": 0, "reset_at": 1699999999},
                    "request_id": "req-def-456",
                    "retry_after": 60
                },
                {
                    "error": "budget_exceeded",
                    "message": "Budget limit exceeded for this organization",
                    "details": {"current_spend": 1000.0, "budget_limit": 1000.0},
                    "request_id": "req-ghi-789",
                    "retry_after": None
                }
            ]
        }
    }


class ErrorCode(str, Enum):
    """
    Enumeration of standard error codes.
    
    Provides consistent error codes across the enterprise module
    for easier error handling and monitoring.
    
    Requirements: 22.3
    """
    # Authentication errors
    AUTH_ERROR = "auth_error"
    TOKEN_EXPIRED = "token_expired"
    TOKEN_INVALID = "token_invalid"
    
    # Authorization errors
    FORBIDDEN = "forbidden"
    TENANT_VIOLATION = "tenant_violation"
    INSUFFICIENT_PERMISSIONS = "insufficient_permissions"
    
    # Rate limiting errors
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    
    # Budget errors
    BUDGET_EXCEEDED = "budget_exceeded"
    BUDGET_SOFT_LIMIT = "budget_soft_limit"
    
    # Resource errors
    NOT_FOUND = "not_found"
    ALREADY_EXISTS = "already_exists"
    
    # Validation errors
    VALIDATION_ERROR = "validation_error"
    INVALID_REQUEST = "invalid_request"
    
    # External service errors
    SERVICE_UNAVAILABLE = "service_unavailable"
    EXTERNAL_SERVICE_ERROR = "external_service_error"
    
    # Internal errors
    INTERNAL_ERROR = "internal_error"


class HealthStatus(str, Enum):
    """
    Health check status values.
    
    Defines the possible states for health checks.
    
    Requirements: 22.7
    """
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class ComponentHealth(BaseModel):
    """
    Health status of a single component.
    
    This model represents the health status of an individual
    component or dependency.
    
    Attributes:
        name: Name of the component
        status: Current health status
        message: Additional status message (optional)
        latency_ms: Response latency in milliseconds (optional)
        last_check: When the component was last checked
    
    Requirements: 22.7
    """
    name: str = Field(
        ...,
        description="Name of the component"
    )
    status: HealthStatus = Field(
        ...,
        description="Current health status"
    )
    message: Optional[str] = Field(
        default=None,
        description="Additional status message"
    )
    latency_ms: Optional[float] = Field(
        default=None,
        description="Response latency in milliseconds"
    )
    last_check: Optional[datetime] = Field(
        default=None,
        description="When the component was last checked"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "name": "database",
                    "status": "healthy",
                    "message": "Connection pool active",
                    "latency_ms": 5.2,
                    "last_check": "2024-01-15T10:30:00Z"
                },
                {
                    "name": "redis",
                    "status": "degraded",
                    "message": "High latency detected",
                    "latency_ms": 150.0,
                    "last_check": "2024-01-15T10:30:00Z"
                }
            ]
        }
    }


class HealthCheckResponse(BaseModel):
    """
    Overall health check response.
    
    This model provides the aggregate health status of the
    enterprise module and all its dependencies.
    
    Attributes:
        status: Overall health status
        version: Module version
        timestamp: When the health check was performed
        components: Health status of individual components
    
    Requirements: 22.7
    """
    status: HealthStatus = Field(
        ...,
        description="Overall health status"
    )
    version: str = Field(
        ...,
        description="Module version"
    )
    timestamp: datetime = Field(
        ...,
        description="When the health check was performed"
    )
    components: List[ComponentHealth] = Field(
        default_factory=list,
        description="Health status of individual components"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "status": "healthy",
                    "version": "1.0.0",
                    "timestamp": "2024-01-15T10:30:00Z",
                    "components": [
                        {"name": "database", "status": "healthy", "latency_ms": 5.2},
                        {"name": "redis", "status": "healthy", "latency_ms": 2.1}
                    ]
                }
            ]
        }
    }


class PaginationParams(BaseModel):
    """
    Pagination parameters for list endpoints.
    
    This model provides standard pagination parameters used
    across list/query endpoints.
    
    Attributes:
        page: Page number (1-indexed)
        page_size: Number of items per page
        sort_by: Field to sort by (optional)
        sort_order: Sort order ('asc' or 'desc')
    """
    page: int = Field(
        default=1,
        ge=1,
        description="Page number (1-indexed)"
    )
    page_size: int = Field(
        default=50,
        ge=1,
        le=1000,
        description="Number of items per page"
    )
    sort_by: Optional[str] = Field(
        default=None,
        description="Field to sort by"
    )
    sort_order: str = Field(
        default="desc",
        pattern="^(asc|desc)$",
        description="Sort order ('asc' or 'desc')"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "page": 1,
                    "page_size": 50,
                    "sort_by": "created_at",
                    "sort_order": "desc"
                }
            ]
        }
    }


class PaginatedResponse(BaseModel):
    """
    Paginated response wrapper.
    
    This model wraps list responses with pagination metadata.
    
    Attributes:
        items: List of items for the current page
        total: Total number of items across all pages
        page: Current page number
        page_size: Number of items per page
        total_pages: Total number of pages
        has_next: Whether there is a next page
        has_previous: Whether there is a previous page
    """
    items: List[Any] = Field(
        ...,
        description="List of items for the current page"
    )
    total: int = Field(
        ...,
        description="Total number of items across all pages"
    )
    page: int = Field(
        ...,
        description="Current page number"
    )
    page_size: int = Field(
        ...,
        description="Number of items per page"
    )
    total_pages: int = Field(
        ...,
        description="Total number of pages"
    )
    has_next: bool = Field(
        ...,
        description="Whether there is a next page"
    )
    has_previous: bool = Field(
        ...,
        description="Whether there is a previous page"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "items": [{"id": "1"}, {"id": "2"}],
                    "total": 100,
                    "page": 1,
                    "page_size": 50,
                    "total_pages": 2,
                    "has_next": True,
                    "has_previous": False
                }
            ]
        }
    }


class DateRange(BaseModel):
    """
    Date range for filtering queries.
    
    This model provides a standard date range filter used
    across query endpoints.
    
    Attributes:
        start_date: Start of the date range (inclusive)
        end_date: End of the date range (inclusive)
    """
    start_date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="Start of the date range (YYYY-MM-DD, inclusive)"
    )
    end_date: str = Field(
        ...,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="End of the date range (YYYY-MM-DD, inclusive)"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "start_date": "2024-01-01",
                    "end_date": "2024-01-31"
                }
            ]
        }
    }
