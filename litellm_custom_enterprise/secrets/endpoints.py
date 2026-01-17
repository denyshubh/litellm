"""
Secret Management REST API Endpoints

Provides REST API endpoints for tenant-isolated secret management.

Requirements: 15.6
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from litellm_custom_enterprise.secrets.base import (
    SecretMetadata,
    SecretType,
    SecretWriteResult,
    TenantSecretManager,
)
from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/custom", tags=["custom-enterprise-secrets"])


# ============================================================================
# Request/Response Models
# ============================================================================

class SecretWriteRequest(BaseModel):
    """Request model for writing a secret."""
    name: str = Field(..., description="Secret name")
    value: str = Field(..., description="Secret value")
    secret_type: Optional[str] = Field(None, description="Type of secret")
    provider: Optional[str] = Field(None, description="Provider (openai, anthropic, etc.)")
    description: Optional[str] = Field(None, description="Description")
    tags: Optional[Dict[str, str]] = Field(None, description="Tags")


class SecretRotateRequest(BaseModel):
    """Request model for rotating a secret."""
    new_value: str = Field(..., description="New secret value")


class SecretMetadataResponse(BaseModel):
    """Response model for secret metadata."""
    name: str
    secret_type: str
    provider: Optional[str] = None
    description: Optional[str] = None
    version: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    expires_at: Optional[str] = None
    last_rotated_at: Optional[str] = None
    tags: Dict[str, str] = {}


class SecretWriteResponse(BaseModel):
    """Response model for secret write operations."""
    name: str
    version: str
    created: bool
    message: str


class SecretListResponse(BaseModel):
    """Response model for listing secrets."""
    secrets: List[SecretMetadataResponse]
    total: int


# ============================================================================
# Dependency Injection
# ============================================================================

_secret_manager: Optional[TenantSecretManager] = None
_audit_logger = None


def get_secret_manager() -> TenantSecretManager:
    """Get the configured secret manager."""
    if _secret_manager is None:
        raise HTTPException(
            status_code=503,
            detail="Secret manager not configured"
        )
    return _secret_manager


def init_secret_manager(
    manager: TenantSecretManager,
    audit_logger: Any = None
) -> None:
    """
    Initialize the secret manager.
    
    Args:
        manager: The TenantSecretManager implementation.
        audit_logger: Optional AuditLogger for logging secret access.
    """
    global _secret_manager, _audit_logger
    _secret_manager = manager
    _audit_logger = audit_logger
    logger.info(f"Secret manager initialized: {type(manager).__name__}")


def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)


def require_org_context(request: Request) -> TenantContext:
    """Require organization context."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    if not context.organization_id:
        raise HTTPException(status_code=403, detail="Organization context required")
    return context


def require_secret_admin(request: Request) -> TenantContext:
    """Require secret admin permission (org admin or team admin)."""
    context = require_org_context(request)
    if context.role not in (TenantRole.ORG_ADMIN, TenantRole.TEAM_ADMIN):
        raise HTTPException(
            status_code=403,
            detail="Admin privileges required for secret management"
        )
    return context


async def log_secret_access(
    user_id: str,
    secret_name: str,
    organization_id: str,
    action: str,
    request: Optional[Request] = None
) -> None:
    """Log secret access to audit log."""
    if _audit_logger:
        try:
            await _audit_logger.log_secret_access(
                user_id=user_id,
                secret_name=secret_name,
                organization_id=organization_id,
                action=action,
                request=request
            )
        except Exception as e:
            logger.warning(f"Failed to log secret access: {e}")


# ============================================================================
# Secret Endpoints
# Requirements: 15.6
# ============================================================================

@router.get(
    "/secrets",
    response_model=SecretListResponse,
    summary="List secrets",
    description="List all secrets for the organization (metadata only, no values)."
)
async def list_secrets(
    request: Request,
    context: TenantContext = Depends(require_org_context),
    manager: TenantSecretManager = Depends(get_secret_manager)
) -> SecretListResponse:
    """List secrets for the organization."""
    try:
        secrets = await manager.list_secrets(context.organization_id)
        
        # Log access
        await log_secret_access(
            user_id=context.user_id,
            secret_name="*",
            organization_id=context.organization_id,
            action="list",
            request=request
        )
        
        items = [
            SecretMetadataResponse(
                name=s.name,
                secret_type=s.secret_type.value,
                provider=s.provider,
                description=s.description,
                version=s.version,
                created_at=s.created_at.isoformat() if s.created_at else None,
                updated_at=s.updated_at.isoformat() if s.updated_at else None,
                expires_at=s.expires_at.isoformat() if s.expires_at else None,
                last_rotated_at=s.last_rotated_at.isoformat() if s.last_rotated_at else None,
                tags=s.tags
            )
            for s in secrets
        ]
        
        return SecretListResponse(secrets=items, total=len(items))
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to list secrets: {e}")
        raise HTTPException(status_code=500, detail="Failed to list secrets")


@router.get(
    "/secrets/{secret_name}",
    response_model=SecretMetadataResponse,
    summary="Get secret metadata",
    description="Get metadata for a specific secret (no value returned)."
)
async def get_secret_metadata(
    secret_name: str,
    request: Request,
    context: TenantContext = Depends(require_org_context),
    manager: TenantSecretManager = Depends(get_secret_manager)
) -> SecretMetadataResponse:
    """Get secret metadata."""
    try:
        secrets = await manager.list_secrets(context.organization_id)
        
        for s in secrets:
            if s.name == secret_name:
                # Log access
                await log_secret_access(
                    user_id=context.user_id,
                    secret_name=secret_name,
                    organization_id=context.organization_id,
                    action="read_metadata",
                    request=request
                )
                
                return SecretMetadataResponse(
                    name=s.name,
                    secret_type=s.secret_type.value,
                    provider=s.provider,
                    description=s.description,
                    version=s.version,
                    created_at=s.created_at.isoformat() if s.created_at else None,
                    updated_at=s.updated_at.isoformat() if s.updated_at else None,
                    expires_at=s.expires_at.isoformat() if s.expires_at else None,
                    last_rotated_at=s.last_rotated_at.isoformat() if s.last_rotated_at else None,
                    tags=s.tags
                )
        
        raise HTTPException(status_code=404, detail="Secret not found")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to get secret metadata: {e}")
        raise HTTPException(status_code=500, detail="Failed to get secret metadata")


@router.get(
    "/secrets/{secret_name}/value",
    summary="Get secret value",
    description="Get the actual secret value. Requires admin privileges."
)
async def get_secret_value(
    secret_name: str,
    request: Request,
    context: TenantContext = Depends(require_secret_admin),
    manager: TenantSecretManager = Depends(get_secret_manager)
) -> Dict[str, str]:
    """Get secret value (admin only)."""
    try:
        value = await manager.read_secret(context.organization_id, secret_name)
        
        if value is None:
            raise HTTPException(status_code=404, detail="Secret not found")
        
        # Log access
        await log_secret_access(
            user_id=context.user_id,
            secret_name=secret_name,
            organization_id=context.organization_id,
            action="read",
            request=request
        )
        
        return {"name": secret_name, "value": value}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to get secret value: {e}")
        raise HTTPException(status_code=500, detail="Failed to get secret value")


@router.post(
    "/secrets",
    response_model=SecretWriteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or update secret",
    description="Create a new secret or update an existing one. Requires admin privileges."
)
async def write_secret(
    data: SecretWriteRequest,
    request: Request,
    context: TenantContext = Depends(require_secret_admin),
    manager: TenantSecretManager = Depends(get_secret_manager)
) -> SecretWriteResponse:
    """Create or update a secret."""
    try:
        # Build metadata
        metadata = {}
        if data.secret_type:
            try:
                metadata["secret_type"] = SecretType(data.secret_type)
            except ValueError:
                metadata["secret_type"] = SecretType.OTHER
        if data.provider:
            metadata["provider"] = data.provider
        if data.description:
            metadata["description"] = data.description
        if data.tags:
            metadata["tags"] = data.tags
        
        result = await manager.write_secret(
            organization_id=context.organization_id,
            secret_name=data.name,
            secret_value=data.value,
            metadata=metadata if metadata else None
        )
        
        # Log access
        await log_secret_access(
            user_id=context.user_id,
            secret_name=data.name,
            organization_id=context.organization_id,
            action="create" if result.created else "update",
            request=request
        )
        
        return SecretWriteResponse(
            name=result.name,
            version=result.version,
            created=result.created,
            message="Secret created" if result.created else "Secret updated"
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to write secret: {e}")
        raise HTTPException(status_code=500, detail="Failed to write secret")


@router.post(
    "/secrets/{secret_name}/rotate",
    response_model=SecretWriteResponse,
    summary="Rotate secret",
    description="Rotate a secret to a new value. Requires admin privileges."
)
async def rotate_secret(
    secret_name: str,
    data: SecretRotateRequest,
    request: Request,
    context: TenantContext = Depends(require_secret_admin),
    manager: TenantSecretManager = Depends(get_secret_manager)
) -> SecretWriteResponse:
    """Rotate a secret."""
    try:
        result = await manager.rotate_secret(
            organization_id=context.organization_id,
            secret_name=secret_name,
            new_value=data.new_value
        )
        
        # Log access
        await log_secret_access(
            user_id=context.user_id,
            secret_name=secret_name,
            organization_id=context.organization_id,
            action="rotate",
            request=request
        )
        
        return SecretWriteResponse(
            name=result.name,
            version=result.version,
            created=False,
            message="Secret rotated successfully"
        )
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to rotate secret: {e}")
        raise HTTPException(status_code=500, detail="Failed to rotate secret")


@router.delete(
    "/secrets/{secret_name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete secret",
    description="Delete a secret. Requires admin privileges."
)
async def delete_secret(
    secret_name: str,
    request: Request,
    context: TenantContext = Depends(require_secret_admin),
    manager: TenantSecretManager = Depends(get_secret_manager)
) -> None:
    """Delete a secret."""
    try:
        deleted = await manager.delete_secret(
            organization_id=context.organization_id,
            secret_name=secret_name
        )
        
        if not deleted:
            raise HTTPException(status_code=404, detail="Secret not found")
        
        # Log access
        await log_secret_access(
            user_id=context.user_id,
            secret_name=secret_name,
            organization_id=context.organization_id,
            action="delete",
            request=request
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to delete secret: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete secret")
