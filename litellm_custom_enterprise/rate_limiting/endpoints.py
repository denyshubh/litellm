"""
Rate Limiting REST API Endpoints

Provides REST API endpoints for rate limit configuration and status.

Requirements: 11.7
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/custom", tags=["custom-enterprise-rate-limits"])


# ============================================================================
# Request/Response Models
# ============================================================================

class RateLimitConfigRequest(BaseModel):
    """Request model for setting rate limits."""
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    window_seconds: Optional[int] = Field(None, description="Sliding window size in seconds")


class RateLimitConfigResponse(BaseModel):
    """Response model for rate limit configuration."""
    entity_type: str
    entity_id: str
    rpm_limit: Optional[int] = None
    tpm_limit: Optional[int] = None
    window_seconds: int = 60


class RateLimitStatusResponse(BaseModel):
    """Response model for rate limit status."""
    entity_type: str
    entity_id: str
    rpm: Optional[Dict[str, Any]] = None
    tpm: Optional[Dict[str, Any]] = None


# ============================================================================
# Dependency Injection
# ============================================================================

_rate_limiter = None
_prisma_client = None


def get_rate_limiter():
    """Get the RateLimiter instance."""
    if _rate_limiter is None:
        raise HTTPException(status_code=500, detail="Rate limiter not initialized")
    return _rate_limiter


def init_rate_limit_handlers(
    redis_client: Any,
    prisma_client: Any
) -> None:
    """
    Initialize rate limit handlers.
    
    Args:
        redis_client: Redis client for rate limiting.
        prisma_client: Prisma client for config storage.
    """
    global _rate_limiter, _prisma_client
    
    from litellm_custom_enterprise.rate_limiting.limiter import RateLimiter
    
    _prisma_client = prisma_client
    _rate_limiter = RateLimiter(redis_client, prisma_client)
    
    logger.info("Enterprise rate limit handlers initialized")


def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)


def require_org_admin(request: Request) -> TenantContext:
    """Require organization admin role."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    if context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(status_code=403, detail="Organization admin privileges required")
    return context


# ============================================================================
# Rate Limit Endpoints
# Requirements: 11.7
# ============================================================================

@router.get(
    "/rate-limits/{entity_type}/{entity_id}",
    response_model=RateLimitConfigResponse,
    summary="Get rate limit configuration",
    description="Get rate limit configuration for an entity."
)
async def get_rate_limit_config(
    entity_type: str,
    entity_id: str,
    request: Request = None,
    limiter=Depends(get_rate_limiter)
) -> RateLimitConfigResponse:
    """Get rate limit configuration."""
    if entity_type not in ["organization", "team", "user", "key"]:
        raise HTTPException(status_code=400, detail="Invalid entity type")
    
    try:
        config = await limiter._get_limit_config(entity_type, entity_id)
        
        return RateLimitConfigResponse(
            entity_type=entity_type,
            entity_id=entity_id,
            rpm_limit=config.rpm_limit,
            tpm_limit=config.tpm_limit,
            window_seconds=config.window_seconds
        )
    except Exception as e:
        logger.exception(f"Failed to get rate limit config: {e}")
        raise HTTPException(status_code=500, detail="Failed to get rate limit configuration")


@router.put(
    "/rate-limits/{entity_type}/{entity_id}",
    response_model=RateLimitConfigResponse,
    summary="Set rate limit configuration",
    description="Set rate limit configuration for an entity."
)
async def set_rate_limit_config(
    entity_type: str,
    entity_id: str,
    data: RateLimitConfigRequest,
    request: Request = None,
    limiter=Depends(get_rate_limiter)
) -> RateLimitConfigResponse:
    """Set rate limit configuration."""
    if entity_type not in ["organization", "team", "user", "key"]:
        raise HTTPException(status_code=400, detail="Invalid entity type")
    
    # Require org admin for rate limit changes
    context = get_tenant_context_from_request(request)
    if context and context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(status_code=403, detail="Organization admin privileges required")
    
    try:
        await limiter.set_rate_limit(
            entity_type=entity_type,
            entity_id=entity_id,
            rpm_limit=data.rpm_limit,
            tpm_limit=data.tpm_limit,
            window_seconds=data.window_seconds
        )
        
        # Return updated config
        config = await limiter._get_limit_config(entity_type, entity_id)
        
        return RateLimitConfigResponse(
            entity_type=entity_type,
            entity_id=entity_id,
            rpm_limit=config.rpm_limit,
            tpm_limit=config.tpm_limit,
            window_seconds=config.window_seconds
        )
    except Exception as e:
        logger.exception(f"Failed to set rate limit config: {e}")
        raise HTTPException(status_code=500, detail="Failed to set rate limit configuration")


@router.get(
    "/rate-limits/{entity_type}/{entity_id}/status",
    response_model=RateLimitStatusResponse,
    summary="Get rate limit status",
    description="Get current rate limit usage status for an entity."
)
async def get_rate_limit_status(
    entity_type: str,
    entity_id: str,
    request: Request = None,
    limiter=Depends(get_rate_limiter)
) -> RateLimitStatusResponse:
    """Get current rate limit status."""
    if entity_type not in ["organization", "team", "user", "key"]:
        raise HTTPException(status_code=400, detail="Invalid entity type")
    
    try:
        config = await limiter._get_limit_config(entity_type, entity_id)
        
        rpm_status = None
        tpm_status = None
        
        if config.rpm_limit:
            rpm_usage = await limiter.get_current_usage(entity_type, entity_id, "rpm")
            rpm_status = {
                "limit": config.rpm_limit,
                "current": rpm_usage,
                "remaining": max(0, config.rpm_limit - rpm_usage),
                "window_seconds": config.window_seconds
            }
        
        if config.tpm_limit:
            tpm_usage = await limiter.get_current_usage(entity_type, entity_id, "tpm")
            tpm_status = {
                "limit": config.tpm_limit,
                "current": tpm_usage,
                "remaining": max(0, config.tpm_limit - tpm_usage),
                "window_seconds": config.window_seconds
            }
        
        return RateLimitStatusResponse(
            entity_type=entity_type,
            entity_id=entity_id,
            rpm=rpm_status,
            tpm=tpm_status
        )
    except Exception as e:
        logger.exception(f"Failed to get rate limit status: {e}")
        raise HTTPException(status_code=500, detail="Failed to get rate limit status")


@router.delete(
    "/rate-limits/{entity_type}/{entity_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete rate limit configuration",
    description="Delete rate limit configuration for an entity."
)
async def delete_rate_limit_config(
    entity_type: str,
    entity_id: str,
    request: Request = None,
    limiter=Depends(get_rate_limiter)
) -> None:
    """Delete rate limit configuration."""
    if entity_type not in ["organization", "team", "user", "key"]:
        raise HTTPException(status_code=400, detail="Invalid entity type")
    
    # Require org admin
    context = get_tenant_context_from_request(request)
    if context and context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(status_code=403, detail="Organization admin privileges required")
    
    try:
        if _prisma_client:
            await _prisma_client.db.litellm_ratelimitconfig.delete_many(
                where={
                    "entity_type": entity_type,
                    "entity_id": entity_id
                }
            )
        
        # Invalidate cache
        limiter.invalidate_cache(entity_type, entity_id)
        
    except Exception as e:
        logger.exception(f"Failed to delete rate limit config: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete rate limit configuration")
