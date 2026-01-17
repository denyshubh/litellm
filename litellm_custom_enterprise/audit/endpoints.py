"""
Audit Log REST API Endpoints

Provides REST API endpoints for querying audit logs.

Requirements: 12.7
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/custom", tags=["custom-enterprise-audit"])


# ============================================================================
# Request/Response Models
# ============================================================================

class AuditLogEntryResponse(BaseModel):
    """Response model for audit log entry."""
    id: str
    timestamp: str
    action: str
    actor_id: str
    actor_type: str
    resource_type: str
    resource_id: str
    organization_id: Optional[str] = None
    team_id: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    before_value: Optional[Dict[str, Any]] = None
    after_value: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = {}


class AuditLogListResponse(BaseModel):
    """Response model for audit log list."""
    items: List[AuditLogEntryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ============================================================================
# Dependency Injection
# ============================================================================

_audit_logger = None
_audit_query_service = None
_prisma_client = None


def get_audit_query_service():
    """Get the AuditQueryService instance."""
    if _audit_query_service is None:
        raise HTTPException(status_code=500, detail="Audit query service not initialized")
    return _audit_query_service


def init_audit_handlers(prisma_client: Any) -> Any:
    """
    Initialize audit handlers.
    
    Args:
        prisma_client: The Prisma client for database operations.
    
    Returns:
        The AuditLogger instance.
    """
    global _audit_logger, _audit_query_service, _prisma_client
    
    from litellm_custom_enterprise.audit.logger import AuditLogger, AuditQueryService
    
    _prisma_client = prisma_client
    _audit_logger = AuditLogger(prisma_client)
    _audit_query_service = AuditQueryService(prisma_client)
    
    logger.info("Enterprise audit handlers initialized")
    
    return _audit_logger


def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)


def require_audit_read(request: Request) -> TenantContext:
    """Require audit read permission (org admin only)."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    if context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(status_code=403, detail="Organization admin privileges required")
    return context


# ============================================================================
# Audit Log Endpoints
# Requirements: 12.7
# ============================================================================

@router.get(
    "/audit-logs",
    response_model=AuditLogListResponse,
    summary="Query audit logs",
    description="Query audit logs with filters and pagination."
)
async def query_audit_logs(
    organization_id: Optional[str] = Query(None, description="Filter by organization"),
    actor_id: Optional[str] = Query(None, description="Filter by actor"),
    action: Optional[str] = Query(None, description="Filter by action type"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    start_date: Optional[str] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format)"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    request: Request = None,
    query_service=Depends(get_audit_query_service)
) -> AuditLogListResponse:
    """Query audit logs."""
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        # Non-admins can only see their own organization's logs
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(status_code=403, detail="Organization admin privileges required")
        # Force organization filter for tenant users
        if organization_id and organization_id != context.organization_id:
            raise HTTPException(status_code=403, detail="Cannot view logs for another organization")
        organization_id = context.organization_id
    
    # Parse dates
    start_dt = None
    end_dt = None
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid start_date format")
    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid end_date format")
    
    try:
        entries, total = await query_service.query_logs(
            organization_id=organization_id,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            start_date=start_dt,
            end_date=end_dt,
            page=page,
            page_size=page_size
        )
        
        items = [
            AuditLogEntryResponse(
                id=e.id,
                timestamp=e.timestamp.isoformat(),
                action=e.action.value,
                actor_id=e.actor_id,
                actor_type=e.actor_type,
                resource_type=e.resource_type,
                resource_id=e.resource_id,
                organization_id=e.organization_id,
                team_id=e.team_id,
                ip_address=e.ip_address,
                user_agent=e.user_agent,
                before_value=e.before_value,
                after_value=e.after_value,
                metadata=e.metadata
            )
            for e in entries
        ]
        
        total_pages = (total + page_size - 1) // page_size
        
        return AuditLogListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages
        )
        
    except Exception as e:
        logger.exception(f"Failed to query audit logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to query audit logs")


@router.get(
    "/audit-logs/{entry_id}",
    response_model=AuditLogEntryResponse,
    summary="Get audit log entry",
    description="Get a single audit log entry by ID."
)
async def get_audit_log_entry(
    entry_id: str,
    request: Request = None,
    query_service=Depends(get_audit_query_service)
) -> AuditLogEntryResponse:
    """Get a single audit log entry."""
    # Require org admin
    context = get_tenant_context_from_request(request)
    if context and context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(status_code=403, detail="Organization admin privileges required")
    
    try:
        entry = await query_service.get_entry(entry_id)
        
        if entry is None:
            raise HTTPException(status_code=404, detail="Audit log entry not found")
        
        # Validate tenant access
        if context and entry.organization_id:
            if entry.organization_id != context.organization_id:
                raise HTTPException(status_code=403, detail="Access denied")
        
        return AuditLogEntryResponse(
            id=entry.id,
            timestamp=entry.timestamp.isoformat(),
            action=entry.action.value,
            actor_id=entry.actor_id,
            actor_type=entry.actor_type,
            resource_type=entry.resource_type,
            resource_id=entry.resource_id,
            organization_id=entry.organization_id,
            team_id=entry.team_id,
            ip_address=entry.ip_address,
            user_agent=entry.user_agent,
            before_value=entry.before_value,
            after_value=entry.after_value,
            metadata=entry.metadata
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to get audit log entry: {e}")
        raise HTTPException(status_code=500, detail="Failed to get audit log entry")
