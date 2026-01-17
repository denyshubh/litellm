"""
Rate Limit Middleware

Middleware for automatic rate limit checking and enforcement.

Requirements: 11.1, 11.2, 11.4
"""

import logging
from typing import Any, Callable, List, Optional, Set

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from litellm_custom_enterprise.rate_limiting.limiter import (
    RateLimiter,
    RateLimitResult,
    RateLimitExceededError,
)

# Configure logging
logger = logging.getLogger(__name__)

# Routes exempt from rate limiting
EXEMPT_ROUTES: Set[str] = {
    "/health",
    "/health/liveliness",
    "/health/readiness",
    "/",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/metrics",
}

# Route prefixes exempt from rate limiting
EXEMPT_PREFIXES: List[str] = [
    "/auth/",
    "/sso/",
]


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Middleware for rate limit enforcement.
    
    This middleware:
    - Checks rate limits at organization, team, user, and key levels
    - Returns 429 responses when limits are exceeded
    - Adds rate limit headers to responses
    
    Requirements: 11.1, 11.2, 11.4
    
    Attributes:
        rate_limiter: The RateLimiter instance
        check_rpm: Whether to check RPM limits
        check_tpm: Whether to check TPM limits (post-request)
    """
    
    def __init__(
        self,
        app: Any,
        rate_limiter: RateLimiter,
        check_rpm: bool = True,
        check_tpm: bool = False,  # TPM checked post-request
        exempt_routes: Optional[Set[str]] = None
    ):
        """
        Initialize the RateLimitMiddleware.
        
        Args:
            app: The FastAPI/Starlette application.
            rate_limiter: The RateLimiter instance.
            check_rpm: Whether to check RPM limits.
            check_tpm: Whether to check TPM limits pre-request.
            exempt_routes: Additional routes to exempt.
        """
        super().__init__(app)
        self.rate_limiter = rate_limiter
        self.check_rpm = check_rpm
        self.check_tpm = check_tpm
        self.exempt_routes = EXEMPT_ROUTES.copy()
        if exempt_routes:
            self.exempt_routes.update(exempt_routes)
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Response]
    ) -> Response:
        """
        Process request with rate limit checking.
        
        Args:
            request: The incoming HTTP request.
            call_next: The next middleware/handler.
        
        Returns:
            The HTTP response.
        """
        # Check if route is exempt
        if self._is_exempt_route(request):
            return await call_next(request)
        
        # Get tenant context from request
        tenant_context = getattr(request.state, "tenant_context", None)
        
        if tenant_context is None:
            # No tenant context - skip rate limiting
            return await call_next(request)
        
        # Collect rate limit results for headers
        rate_limit_results: List[tuple] = []
        
        try:
            # Check rate limits at each level
            if self.check_rpm:
                await self._check_entity_limits(
                    tenant_context,
                    "rpm",
                    1,
                    rate_limit_results
                )
            
            # Process the request
            response = await call_next(request)
            
            # Add rate limit headers
            self._add_rate_limit_headers(response, rate_limit_results)
            
            return response
            
        except RateLimitExceededError as e:
            logger.warning(
                f"Rate limit exceeded: {e.entity_type}:{e.entity_id} "
                f"({e.limit_type})"
            )
            
            return JSONResponse(
                status_code=429,
                content={
                    "error": "rate_limit_exceeded",
                    "message": f"Rate limit exceeded. Please retry after {e.result.retry_after} seconds.",
                    "details": {
                        "entity_type": e.entity_type,
                        "limit_type": e.limit_type,
                        "limit": e.result.limit,
                        "remaining": e.result.remaining,
                        "reset_at": e.result.reset_at
                    }
                },
                headers=self.rate_limiter.get_rate_limit_headers(e.result, e.limit_type)
            )
        except Exception as e:
            logger.exception(f"Rate limit middleware error: {e}")
            # On error, allow the request (fail open)
            return await call_next(request)
    
    def _is_exempt_route(self, request: Request) -> bool:
        """Check if route is exempt from rate limiting."""
        path = request.url.path
        
        # Check exact matches
        if path in self.exempt_routes:
            return True
        
        # Check prefix matches
        for prefix in EXEMPT_PREFIXES:
            if path.startswith(prefix):
                return True
        
        return False
    
    async def _check_entity_limits(
        self,
        tenant_context: Any,
        limit_type: str,
        increment: int,
        results: List[tuple]
    ) -> None:
        """
        Check rate limits for all entities in tenant context.
        
        Args:
            tenant_context: The tenant context.
            limit_type: Type of limit (rpm, tpm).
            increment: Amount to increment.
            results: List to append results to.
        
        Raises:
            RateLimitExceededError: If any limit is exceeded.
        """
        # Check organization limit
        if tenant_context.organization_id:
            result = await self.rate_limiter.check_rate_limit(
                "organization",
                tenant_context.organization_id,
                limit_type,
                increment
            )
            results.append(("organization", limit_type, result))
            
            if not result.allowed:
                raise RateLimitExceededError(
                    message="Organization rate limit exceeded",
                    entity_type="organization",
                    entity_id=tenant_context.organization_id,
                    limit_type=limit_type,
                    result=result
                )
        
        # Check team limit
        if tenant_context.team_id:
            result = await self.rate_limiter.check_rate_limit(
                "team",
                tenant_context.team_id,
                limit_type,
                increment
            )
            results.append(("team", limit_type, result))
            
            if not result.allowed:
                raise RateLimitExceededError(
                    message="Team rate limit exceeded",
                    entity_type="team",
                    entity_id=tenant_context.team_id,
                    limit_type=limit_type,
                    result=result
                )
        
        # Check user limit
        if tenant_context.user_id:
            result = await self.rate_limiter.check_rate_limit(
                "user",
                tenant_context.user_id,
                limit_type,
                increment
            )
            results.append(("user", limit_type, result))
            
            if not result.allowed:
                raise RateLimitExceededError(
                    message="User rate limit exceeded",
                    entity_type="user",
                    entity_id=tenant_context.user_id,
                    limit_type=limit_type,
                    result=result
                )
    
    def _add_rate_limit_headers(
        self,
        response: Response,
        results: List[tuple]
    ) -> None:
        """Add rate limit headers to response."""
        # Use the most restrictive limit for headers
        for entity_type, limit_type, result in results:
            if result.limit > 0:  # Only add if limit is configured
                headers = self.rate_limiter.get_rate_limit_headers(result, limit_type)
                for key, value in headers.items():
                    # Prefix with entity type to avoid conflicts
                    header_key = f"X-{entity_type.capitalize()}-{key[2:]}"
                    response.headers[header_key] = value


class TPMTracker:
    """
    Tracks token usage for TPM rate limiting.
    
    This class is used as a callback to track token usage
    after requests complete.
    """
    
    def __init__(self, rate_limiter: RateLimiter):
        """
        Initialize the TPMTracker.
        
        Args:
            rate_limiter: The RateLimiter instance.
        """
        self.rate_limiter = rate_limiter
    
    async def track_tokens(
        self,
        organization_id: Optional[str],
        team_id: Optional[str],
        user_id: Optional[str],
        api_key: Optional[str],
        total_tokens: int
    ) -> None:
        """
        Track token usage for TPM limits.
        
        Args:
            organization_id: Organization ID.
            team_id: Team ID.
            user_id: User ID.
            api_key: API key.
            total_tokens: Total tokens used.
        """
        if total_tokens <= 0:
            return
        
        try:
            # Track at each level
            if organization_id:
                await self.rate_limiter.check_rate_limit(
                    "organization", organization_id, "tpm", total_tokens
                )
            
            if team_id:
                await self.rate_limiter.check_rate_limit(
                    "team", team_id, "tpm", total_tokens
                )
            
            if user_id:
                await self.rate_limiter.check_rate_limit(
                    "user", user_id, "tpm", total_tokens
                )
            
            if api_key:
                await self.rate_limiter.check_rate_limit(
                    "key", api_key, "tpm", total_tokens
                )
                
        except Exception as e:
            logger.warning(f"Failed to track TPM: {e}")
