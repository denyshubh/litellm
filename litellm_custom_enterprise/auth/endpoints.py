"""
Authentication REST API Endpoints

Provides REST API endpoints for SSO authentication and AD group mappings:
- /custom/sso/* - SSO login/callback/logout
- /custom/ad-mappings/* - AD group mapping management

Requirements: 5.1, 6.5
"""

import logging
import secrets
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from litellm_custom_enterprise.types.auth import ADGroupMapping
from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/custom", tags=["custom-enterprise-auth"])


# ============================================================================
# Request/Response Models
# ============================================================================

class SSOLoginRequest(BaseModel):
    """Request model for initiating SSO login."""
    redirect_uri: Optional[str] = Field(None, description="Override redirect URI")
    state: Optional[str] = Field(None, description="State parameter for CSRF")
    prompt: Optional[str] = Field(None, description="Login prompt behavior")


class SSOLoginResponse(BaseModel):
    """Response model for SSO login initiation."""
    authorization_url: str = Field(..., description="URL to redirect user to")
    state: str = Field(..., description="State parameter for validation")


class SSOCallbackRequest(BaseModel):
    """Request model for SSO callback."""
    code: str = Field(..., description="Authorization code")
    state: str = Field(..., description="State parameter for validation")


class SSOTokenResponse(BaseModel):
    """Response model for SSO token exchange."""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    id_token: Optional[str] = None
    refresh_token: Optional[str] = None
    user_id: Optional[str] = None
    email: Optional[str] = None
    name: Optional[str] = None


class CreateADMappingRequest(BaseModel):
    """Request model for creating an AD group mapping."""
    ad_group_id: str = Field(..., description="AD group ID or pattern")
    organization_id: str = Field(..., description="Organization ID")
    role: Optional[str] = Field(None, description="Role to assign (org_admin, team_admin, team_member)")
    team_id: Optional[str] = Field(None, description="Team ID to assign")
    priority: int = Field(default=0, description="Priority for conflict resolution")


class ADMappingResponse(BaseModel):
    """Response model for AD group mapping."""
    ad_group_id: str
    organization_id: str
    role: Optional[str] = None
    team_id: Optional[str] = None
    priority: int = 0
    is_pattern: bool = False


class ListADMappingsResponse(BaseModel):
    """Response model for listing AD mappings."""
    items: List[ADMappingResponse]
    total: int


# ============================================================================
# Dependency Injection
# ============================================================================

_entra_handler = None
_ad_group_mapper = None
_prisma_client = None
_audit_logger = None

# State storage for CSRF protection (in production, use Redis)
_state_storage: Dict[str, Dict[str, Any]] = {}


def get_entra_handler():
    """Get the EntraSSOHandler instance."""
    if _entra_handler is None:
        raise HTTPException(
            status_code=500,
            detail="SSO handler not initialized"
        )
    return _entra_handler


def get_ad_group_mapper():
    """Get the ADGroupMapper instance."""
    if _ad_group_mapper is None:
        raise HTTPException(
            status_code=500,
            detail="AD group mapper not initialized"
        )
    return _ad_group_mapper


def init_auth_handlers(
    prisma_client: Any,
    entra_config: Optional[Dict[str, Any]] = None,
    audit_logger: Optional[Any] = None
) -> None:
    """
    Initialize authentication handlers.
    
    Args:
        prisma_client: The Prisma client for database operations.
        entra_config: Entra ID configuration (tenant_id, client_id, etc.).
        audit_logger: Optional audit logger.
    """
    global _entra_handler, _ad_group_mapper, _prisma_client, _audit_logger
    
    _prisma_client = prisma_client
    _audit_logger = audit_logger
    
    # Initialize AD group mapper
    from litellm_custom_enterprise.auth.ad_groups import ADGroupMapper
    _ad_group_mapper = ADGroupMapper(prisma_client, audit_logger)
    
    # Initialize Entra SSO handler if config provided
    if entra_config:
        from litellm_custom_enterprise.auth.entra_sso import EntraSSOHandler
        _entra_handler = EntraSSOHandler(
            tenant_id=entra_config.get("tenant_id", ""),
            client_id=entra_config.get("client_id", ""),
            client_secret=entra_config.get("client_secret"),
            redirect_uri=entra_config.get("redirect_uri"),
            cache_ttl=entra_config.get("cache_ttl", 300)
        )
    
    logger.info("Enterprise auth handlers initialized")


def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)


def require_org_admin(request: Request) -> TenantContext:
    """Require organization admin role."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(
            status_code=403,
            detail="Tenant context required"
        )
    if context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Organization admin privileges required"
        )
    return context


# ============================================================================
# SSO Endpoints
# Requirements: 5.1
# ============================================================================

@router.get(
    "/sso/login",
    response_model=SSOLoginResponse,
    summary="Initiate SSO login",
    description="Generate authorization URL for Microsoft Entra ID SSO login."
)
async def sso_login(
    redirect_uri: Optional[str] = Query(None, description="Override redirect URI"),
    prompt: Optional[str] = Query(None, description="Login prompt behavior"),
    entra_handler=Depends(get_entra_handler)
) -> SSOLoginResponse:
    """
    Initiate SSO login flow.
    
    Requirements: 5.1
    """
    # Generate state for CSRF protection
    state = secrets.token_urlsafe(32)
    
    # Store state for validation
    _state_storage[state] = {
        "redirect_uri": redirect_uri,
        "created_at": __import__("time").time()
    }
    
    # Generate authorization URL
    auth_url = entra_handler.get_authorization_url(
        redirect_uri=redirect_uri,
        state=state,
        prompt=prompt
    )
    
    return SSOLoginResponse(
        authorization_url=auth_url,
        state=state
    )


@router.get(
    "/sso/callback",
    summary="SSO callback",
    description="Handle OAuth callback from Microsoft Entra ID."
)
async def sso_callback(
    code: str = Query(..., description="Authorization code"),
    state: str = Query(..., description="State parameter"),
    error: Optional[str] = Query(None, description="Error code"),
    error_description: Optional[str] = Query(None, description="Error description"),
    request: Request = None,
    entra_handler=Depends(get_entra_handler)
):
    """
    Handle SSO callback.
    
    Requirements: 5.1, 5.6
    """
    # Check for errors from IdP
    if error:
        raise HTTPException(
            status_code=400,
            detail=f"SSO error: {error_description or error}"
        )
    
    # Validate state
    state_data = _state_storage.pop(state, None)
    if state_data is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid or expired state parameter"
        )
    
    # Check state age (5 minute max)
    import time
    if time.time() - state_data.get("created_at", 0) > 300:
        raise HTTPException(
            status_code=400,
            detail="State parameter expired"
        )
    
    try:
        # Exchange code for tokens
        redirect_uri = state_data.get("redirect_uri")
        tokens = await entra_handler.exchange_code_for_token(code, redirect_uri)
        
        # Validate ID token and extract claims
        id_token = tokens.get("id_token")
        if id_token:
            claims = await entra_handler.validate_token(id_token)
            
            # Sync user memberships if AD groups present
            if claims.groups and _ad_group_mapper and _prisma_client:
                # Get user's organization from claims or lookup
                # This would need organization context from the login flow
                pass
            
            return SSOTokenResponse(
                access_token=tokens.get("access_token", ""),
                token_type=tokens.get("token_type", "Bearer"),
                expires_in=tokens.get("expires_in", 3600),
                id_token=id_token,
                refresh_token=tokens.get("refresh_token"),
                user_id=claims.sub,
                email=claims.email,
                name=claims.name
            )
        
        return SSOTokenResponse(
            access_token=tokens.get("access_token", ""),
            token_type=tokens.get("token_type", "Bearer"),
            expires_in=tokens.get("expires_in", 3600),
            refresh_token=tokens.get("refresh_token")
        )
        
    except Exception as e:
        logger.exception(f"SSO callback failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"SSO authentication failed: {str(e)}"
        )


@router.post(
    "/sso/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="SSO logout",
    description="Logout and invalidate tokens."
)
async def sso_logout(
    request: Request,
    entra_handler=Depends(get_entra_handler)
) -> None:
    """
    Handle SSO logout.
    
    Requirements: 5.1
    """
    # Get token from request
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        # Invalidate token cache
        entra_handler.invalidate_token_cache(token)
    
    # In a full implementation, you would also:
    # - Invalidate any session cookies
    # - Redirect to Entra ID logout endpoint
    # - Clear any server-side session state


@router.post(
    "/sso/refresh",
    response_model=SSOTokenResponse,
    summary="Refresh tokens",
    description="Refresh access token using refresh token."
)
async def sso_refresh(
    refresh_token: str = Query(..., description="Refresh token"),
    entra_handler=Depends(get_entra_handler)
) -> SSOTokenResponse:
    """
    Refresh access token.
    
    Requirements: 5.6
    """
    try:
        tokens = await entra_handler.refresh_token(refresh_token)
        
        return SSOTokenResponse(
            access_token=tokens.get("access_token", ""),
            token_type=tokens.get("token_type", "Bearer"),
            expires_in=tokens.get("expires_in", 3600),
            refresh_token=tokens.get("refresh_token")
        )
        
    except Exception as e:
        logger.exception(f"Token refresh failed: {e}")
        raise HTTPException(
            status_code=401,
            detail=f"Token refresh failed: {str(e)}"
        )


# ============================================================================
# AD Group Mapping Endpoints
# Requirements: 6.5
# ============================================================================

@router.post(
    "/ad-mappings",
    response_model=ADMappingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create AD group mapping",
    description="Create a new AD group to role/team mapping."
)
async def create_ad_mapping(
    data: CreateADMappingRequest,
    request: Request,
    ad_mapper=Depends(get_ad_group_mapper)
) -> ADMappingResponse:
    """
    Create a new AD group mapping.
    
    Requirements: 6.5
    """
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != data.organization_id:
            raise HTTPException(
                status_code=403,
                detail="Cannot create mapping for another organization"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=403,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    created_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    try:
        mapping = await ad_mapper.create_mapping(
            organization_id=data.organization_id,
            ad_group_id=data.ad_group_id,
            role=data.role,
            team_id=data.team_id,
            priority=data.priority,
            created_by=created_by
        )
        
        return ADMappingResponse(
            ad_group_id=mapping.ad_group_id,
            organization_id=mapping.organization_id,
            role=mapping.role,
            team_id=mapping.team_id,
            priority=mapping.priority,
            is_pattern=mapping.is_pattern
        )
        
    except Exception as e:
        logger.exception(f"Failed to create AD mapping: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to create AD group mapping"
        )


@router.get(
    "/ad-mappings",
    response_model=ListADMappingsResponse,
    summary="List AD group mappings",
    description="List AD group mappings for an organization."
)
async def list_ad_mappings(
    organization_id: str = Query(..., description="Organization ID"),
    request: Request = None,
    ad_mapper=Depends(get_ad_group_mapper)
) -> ListADMappingsResponse:
    """
    List AD group mappings.
    
    Requirements: 6.5
    """
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context and context.organization_id != organization_id:
        raise HTTPException(
            status_code=403,
            detail="Cannot view mappings for another organization"
        )
    
    try:
        mappings = await ad_mapper.list_mappings(organization_id)
        
        items = [
            ADMappingResponse(
                ad_group_id=m.ad_group_id,
                organization_id=m.organization_id,
                role=m.role,
                team_id=m.team_id,
                priority=m.priority,
                is_pattern=m.is_pattern
            )
            for m in mappings
        ]
        
        return ListADMappingsResponse(
            items=items,
            total=len(items)
        )
        
    except Exception as e:
        logger.exception(f"Failed to list AD mappings: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to list AD group mappings"
        )


@router.delete(
    "/ad-mappings/{ad_group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete AD group mapping",
    description="Delete an AD group mapping."
)
async def delete_ad_mapping(
    ad_group_id: str,
    organization_id: str = Query(..., description="Organization ID"),
    request: Request = None,
    ad_mapper=Depends(get_ad_group_mapper)
) -> None:
    """
    Delete an AD group mapping.
    
    Requirements: 6.5
    """
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != organization_id:
            raise HTTPException(
                status_code=403,
                detail="Cannot delete mapping for another organization"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=403,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    deleted_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    try:
        await ad_mapper.delete_mapping(
            organization_id=organization_id,
            ad_group_id=ad_group_id,
            deleted_by=deleted_by
        )
        
    except Exception as e:
        logger.exception(f"Failed to delete AD mapping: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to delete AD group mapping"
        )
