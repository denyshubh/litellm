"""
Multi-Tenant REST API Endpoints

Provides REST API endpoints for enterprise multi-tenant management:
- /custom/organization/* - Organization CRUD operations
- /custom/team/* - Team CRUD operations
- /custom/membership/* - User membership management

Requirements: 1.7, 2.7, 3.7
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)

# Create router with prefix
router = APIRouter(prefix="/custom", tags=["custom-enterprise"])


# ============================================================================
# Request/Response Models
# ============================================================================

class CreateOrganizationRequest(BaseModel):
    """Request model for creating an organization."""
    organization_alias: str = Field(..., description="Human-readable name for the organization")
    organization_id: Optional[str] = Field(None, description="Custom organization ID (auto-generated if not provided)")
    models: List[str] = Field(default_factory=list, description="List of allowed models")
    max_budget: Optional[float] = Field(None, description="Maximum budget limit")
    soft_budget: Optional[float] = Field(None, description="Soft budget limit for alerts")
    budget_duration: Optional[str] = Field(None, description="Budget reset period (daily, weekly, monthly)")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class UpdateOrganizationRequest(BaseModel):
    """Request model for updating an organization."""
    organization_alias: Optional[str] = Field(None, description="New alias for the organization")
    models: Optional[List[str]] = Field(None, description="Updated list of allowed models")
    max_budget: Optional[float] = Field(None, description="Maximum budget limit")
    soft_budget: Optional[float] = Field(None, description="Soft budget limit for alerts")
    budget_duration: Optional[str] = Field(None, description="Budget reset period")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    blocked: Optional[bool] = Field(None, description="Whether the organization is blocked")


class OrganizationResponse(BaseModel):
    """Response model for organization operations."""
    organization_id: str
    organization_alias: Optional[str] = None
    budget_id: Optional[str] = None
    models: List[str] = []
    spend: float = 0.0
    metadata: Optional[Dict[str, Any]] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class CreateTeamRequest(BaseModel):
    """Request model for creating a team."""
    team_alias: str = Field(..., description="Human-readable name for the team")
    team_id: Optional[str] = Field(None, description="Custom team ID (auto-generated if not provided)")
    organization_id: str = Field(..., description="Parent organization ID")
    models: List[str] = Field(default_factory=list, description="List of allowed models")
    max_budget: Optional[float] = Field(None, description="Maximum budget limit")
    soft_budget: Optional[float] = Field(None, description="Soft budget limit for alerts")
    budget_duration: Optional[str] = Field(None, description="Budget reset period")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class UpdateTeamRequest(BaseModel):
    """Request model for updating a team."""
    team_alias: Optional[str] = Field(None, description="New alias for the team")
    models: Optional[List[str]] = Field(None, description="Updated list of allowed models")
    max_budget: Optional[float] = Field(None, description="Maximum budget limit")
    soft_budget: Optional[float] = Field(None, description="Soft budget limit for alerts")
    budget_duration: Optional[str] = Field(None, description="Budget reset period")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    blocked: Optional[bool] = Field(None, description="Whether the team is blocked")


class TeamResponse(BaseModel):
    """Response model for team operations."""
    team_id: str
    team_alias: Optional[str] = None
    organization_id: Optional[str] = None
    budget_id: Optional[str] = None
    models: List[str] = []
    spend: float = 0.0
    metadata: Optional[Dict[str, Any]] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AddMemberRequest(BaseModel):
    """Request model for adding a member to an organization or team."""
    user_id: str = Field(..., description="User ID to add")
    role: str = Field(default="team_member", description="Role to assign (org_admin, team_admin, team_member)")
    max_budget: Optional[float] = Field(None, description="Budget limit for this member")
    soft_budget: Optional[float] = Field(None, description="Soft budget limit for alerts")
    budget_duration: Optional[str] = Field(None, description="Budget reset period")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")


class UpdateMemberRoleRequest(BaseModel):
    """Request model for updating a member's role."""
    role: str = Field(..., description="New role to assign (org_admin, team_admin, team_member)")


class MembershipResponse(BaseModel):
    """Response model for membership operations."""
    user_id: str
    organization_id: Optional[str] = None
    team_id: Optional[str] = None
    role: Optional[str] = None
    spend: float = 0.0
    budget_id: Optional[str] = None


class SetBudgetRequest(BaseModel):
    """Request model for setting a member's budget."""
    max_budget: Optional[float] = Field(None, description="Maximum budget limit")
    soft_budget: Optional[float] = Field(None, description="Soft budget limit for alerts")
    budget_duration: Optional[str] = Field(None, description="Budget reset period")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")


class ListResponse(BaseModel):
    """Generic list response with pagination."""
    items: List[Any]
    total: int
    page: int
    page_size: int


# ============================================================================
# Dependency Injection
# ============================================================================

# These will be set during module initialization
_prisma_client = None
_organization_manager = None
_team_manager = None
_user_manager = None
_audit_logger = None


def get_prisma_client():
    """Get the Prisma client instance."""
    if _prisma_client is None:
        raise HTTPException(
            status_code=500,
            detail="Database client not initialized"
        )
    return _prisma_client


def get_organization_manager():
    """Get the OrganizationManager instance."""
    if _organization_manager is None:
        raise HTTPException(
            status_code=500,
            detail="Organization manager not initialized"
        )
    return _organization_manager


def get_team_manager():
    """Get the TeamManager instance."""
    if _team_manager is None:
        raise HTTPException(
            status_code=500,
            detail="Team manager not initialized"
        )
    return _team_manager


def get_user_manager():
    """Get the TenantUserManager instance."""
    if _user_manager is None:
        raise HTTPException(
            status_code=500,
            detail="User manager not initialized"
        )
    return _user_manager


def init_managers(
    prisma_client: Any,
    audit_logger: Optional[Any] = None
) -> None:
    """
    Initialize the managers with dependencies.
    
    This should be called during application startup.
    
    Args:
        prisma_client: The Prisma client for database operations.
        audit_logger: Optional audit logger for recording operations.
    """
    global _prisma_client, _organization_manager, _team_manager, _user_manager, _audit_logger
    
    from litellm_custom_enterprise.multi_tenant.manager import (
        OrganizationManager,
        TeamManager,
        TenantUserManager,
    )
    
    _prisma_client = prisma_client
    _audit_logger = audit_logger
    _organization_manager = OrganizationManager(prisma_client, audit_logger)
    _team_manager = TeamManager(prisma_client, audit_logger, _organization_manager)
    _user_manager = TenantUserManager(
        prisma_client, audit_logger, _organization_manager, _team_manager
    )
    
    logger.info("Enterprise multi-tenant managers initialized")


def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)


def require_tenant_context(request: Request) -> TenantContext:
    """Require tenant context, raising 403 if not present."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(
            status_code=403,
            detail="Tenant context required. Use an organization-scoped API key."
        )
    return context


def require_org_admin(request: Request) -> TenantContext:
    """Require organization admin role."""
    context = require_tenant_context(request)
    if context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Organization admin privileges required"
        )
    return context


def require_team_admin_or_higher(request: Request) -> TenantContext:
    """Require team admin or higher role."""
    context = require_tenant_context(request)
    if context.role not in [TenantRole.ORG_ADMIN, TenantRole.TEAM_ADMIN]:
        raise HTTPException(
            status_code=403,
            detail="Team admin privileges required"
        )
    return context


# ============================================================================
# Organization Endpoints
# Requirements: 1.7
# ============================================================================

@router.post(
    "/organization/new",
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new organization",
    description="Create a new organization with optional budget configuration. Requires admin privileges."
)
async def create_organization(
    data: CreateOrganizationRequest,
    request: Request,
    org_manager=Depends(get_organization_manager)
) -> OrganizationResponse:
    """
    Create a new organization.
    
    Requirements: 1.1, 1.2, 1.4
    """
    from litellm_custom_enterprise.multi_tenant.manager import OrganizationAlreadyExistsError
    
    # Get user info from request (set by LiteLLM auth middleware)
    user_auth = getattr(request.state, "user_api_key_dict", None)
    created_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Build budget config
    budget_config = {}
    if data.max_budget is not None:
        budget_config["max_budget"] = data.max_budget
    if data.soft_budget is not None:
        budget_config["soft_budget"] = data.soft_budget
    if data.budget_duration is not None:
        budget_config["budget_duration"] = data.budget_duration
    if data.tpm_limit is not None:
        budget_config["tpm_limit"] = data.tpm_limit
    if data.rpm_limit is not None:
        budget_config["rpm_limit"] = data.rpm_limit
    
    try:
        org = await org_manager.create_organization(
            alias=data.organization_alias,
            budget_config=budget_config if budget_config else None,
            models=data.models,
            metadata=data.metadata,
            created_by=created_by,
            organization_id=data.organization_id
        )
        
        return OrganizationResponse(
            organization_id=org.organization_id,
            organization_alias=org.organization_alias,
            budget_id=org.budget_id,
            models=org.models or [],
            spend=org.spend or 0.0,
            metadata=org.metadata if isinstance(org.metadata, dict) else None
        )
    except OrganizationAlreadyExistsError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )
    except Exception as e:
        logger.exception(f"Failed to create organization: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create organization"
        )


@router.get(
    "/organization/{organization_id}",
    response_model=OrganizationResponse,
    summary="Get organization details",
    description="Get details of a specific organization."
)
async def get_organization(
    organization_id: str,
    request: Request,
    org_manager=Depends(get_organization_manager)
) -> OrganizationResponse:
    """
    Get organization by ID.
    
    Requirements: 1.1
    """
    from litellm_custom_enterprise.multi_tenant.manager import OrganizationNotFoundError
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context and context.organization_id != organization_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this organization"
        )
    
    try:
        org = await org_manager.get_organization(
            organization_id,
            include_budget=True
        )
        
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization {organization_id} not found"
            )
        
        return OrganizationResponse(
            organization_id=org.organization_id,
            organization_alias=org.organization_alias,
            budget_id=org.budget_id,
            models=org.models or [],
            spend=org.spend or 0.0,
            metadata=org.metadata if isinstance(org.metadata, dict) else None
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to get organization: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get organization"
        )


@router.put(
    "/organization/{organization_id}",
    response_model=OrganizationResponse,
    summary="Update organization",
    description="Update an organization's settings. Requires org admin privileges."
)
async def update_organization(
    organization_id: str,
    data: UpdateOrganizationRequest,
    request: Request,
    org_manager=Depends(get_organization_manager)
) -> OrganizationResponse:
    """
    Update organization settings.
    
    Requirements: 1.1, 1.6
    """
    from litellm_custom_enterprise.multi_tenant.manager import OrganizationNotFoundError
    
    # Validate tenant access - must be org admin
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this organization"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    updated_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Build updates dict
    updates = {}
    if data.organization_alias is not None:
        updates["organization_alias"] = data.organization_alias
    if data.models is not None:
        updates["models"] = data.models
    if data.max_budget is not None:
        updates["max_budget"] = data.max_budget
    if data.soft_budget is not None:
        updates["soft_budget"] = data.soft_budget
    if data.budget_duration is not None:
        updates["budget_duration"] = data.budget_duration
    if data.tpm_limit is not None:
        updates["tpm_limit"] = data.tpm_limit
    if data.rpm_limit is not None:
        updates["rpm_limit"] = data.rpm_limit
    if data.metadata is not None:
        updates["metadata"] = data.metadata
    if data.blocked is not None:
        updates["blocked"] = data.blocked
    
    try:
        org = await org_manager.update_organization(
            organization_id=organization_id,
            updates=updates,
            updated_by=updated_by
        )
        
        return OrganizationResponse(
            organization_id=org.organization_id,
            organization_alias=org.organization_alias,
            budget_id=org.budget_id,
            models=org.models or [],
            spend=org.spend or 0.0,
            metadata=org.metadata if isinstance(org.metadata, dict) else None
        )
    except OrganizationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {organization_id} not found"
        )
    except Exception as e:
        logger.exception(f"Failed to update organization: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update organization"
        )


@router.delete(
    "/organization/{organization_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete organization",
    description="Delete an organization and all associated resources. Requires admin privileges."
)
async def delete_organization(
    organization_id: str,
    request: Request,
    org_manager=Depends(get_organization_manager)
) -> None:
    """
    Delete organization with cascade.
    
    Requirements: 1.5
    """
    from litellm_custom_enterprise.multi_tenant.manager import OrganizationNotFoundError
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    deleted_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    try:
        await org_manager.delete_organization(
            organization_id=organization_id,
            deleted_by=deleted_by
        )
    except OrganizationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {organization_id} not found"
        )
    except Exception as e:
        logger.exception(f"Failed to delete organization: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete organization"
        )


@router.get(
    "/organization/list",
    response_model=ListResponse,
    summary="List organizations",
    description="List organizations with optional filters and pagination."
)
async def list_organizations(
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    alias: Optional[str] = Query(None, description="Filter by alias (partial match)"),
    org_manager=Depends(get_organization_manager)
) -> ListResponse:
    """
    List organizations with filters.
    
    Requirements: 1.1
    """
    # Build filters
    filters = {}
    if alias:
        filters["organization_alias"] = alias
    
    # Apply tenant filter if context exists
    context = get_tenant_context_from_request(request)
    if context:
        # Non-admin users can only see their own organization
        filters["organization_id"] = context.organization_id
    
    try:
        orgs = await org_manager.list_organizations(
            filters=filters if filters else None,
            include_budget=True,
            page=page,
            page_size=page_size
        )
        
        items = [
            OrganizationResponse(
                organization_id=org.organization_id,
                organization_alias=org.organization_alias,
                budget_id=org.budget_id,
                models=org.models or [],
                spend=org.spend or 0.0,
                metadata=org.metadata if isinstance(org.metadata, dict) else None
            )
            for org in orgs
        ]
        
        return ListResponse(
            items=items,
            total=len(items),  # TODO: Add proper count query
            page=page,
            page_size=page_size
        )
    except Exception as e:
        logger.exception(f"Failed to list organizations: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list organizations"
        )



# ============================================================================
# Team Endpoints
# Requirements: 2.7
# ============================================================================

@router.post(
    "/team/new",
    response_model=TeamResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new team",
    description="Create a new team within an organization. Requires org admin privileges."
)
async def create_team(
    data: CreateTeamRequest,
    request: Request,
    team_manager=Depends(get_team_manager)
) -> TeamResponse:
    """
    Create a new team.
    
    Requirements: 2.1, 2.2, 2.4
    """
    from litellm_custom_enterprise.multi_tenant.manager import (
        OrganizationNotFoundError,
        TeamAlreadyExistsError,
    )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != data.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot create team in another organization"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    created_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Build budget config
    budget_config = {}
    if data.max_budget is not None:
        budget_config["max_budget"] = data.max_budget
    if data.soft_budget is not None:
        budget_config["soft_budget"] = data.soft_budget
    if data.budget_duration is not None:
        budget_config["budget_duration"] = data.budget_duration
    if data.tpm_limit is not None:
        budget_config["tpm_limit"] = data.tpm_limit
    if data.rpm_limit is not None:
        budget_config["rpm_limit"] = data.rpm_limit
    
    try:
        team = await team_manager.create_team(
            organization_id=data.organization_id,
            alias=data.team_alias,
            budget_config=budget_config if budget_config else None,
            models=data.models,
            metadata=data.metadata,
            created_by=created_by,
            team_id=data.team_id
        )
        
        return TeamResponse(
            team_id=team.team_id,
            team_alias=team.team_alias,
            organization_id=team.organization_id,
            budget_id=team.budget_id,
            models=team.models or [],
            spend=team.spend or 0.0,
            metadata=team.metadata if isinstance(team.metadata, dict) else None
        )
    except OrganizationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {data.organization_id} not found"
        )
    except TeamAlreadyExistsError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )
    except Exception as e:
        logger.exception(f"Failed to create team: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create team"
        )


@router.get(
    "/team/{team_id}",
    response_model=TeamResponse,
    summary="Get team details",
    description="Get details of a specific team."
)
async def get_team(
    team_id: str,
    request: Request,
    team_manager=Depends(get_team_manager)
) -> TeamResponse:
    """
    Get team by ID.
    
    Requirements: 2.1
    """
    from litellm_custom_enterprise.multi_tenant.manager import TeamNotFoundError
    
    try:
        team = await team_manager.get_team(team_id, include_budget=True)
        
        if team is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Team {team_id} not found"
            )
        
        # Validate tenant access
        context = get_tenant_context_from_request(request)
        if context:
            if team.organization_id != context.organization_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied to this team"
                )
            # Team members can only see their own team
            if context.role == TenantRole.TEAM_MEMBER:
                if context.team_id and context.team_id != team_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Access denied to this team"
                    )
        
        return TeamResponse(
            team_id=team.team_id,
            team_alias=team.team_alias,
            organization_id=team.organization_id,
            budget_id=team.budget_id,
            models=team.models or [],
            spend=team.spend or 0.0,
            metadata=team.metadata if isinstance(team.metadata, dict) else None
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to get team: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get team"
        )


@router.put(
    "/team/{team_id}",
    response_model=TeamResponse,
    summary="Update team",
    description="Update a team's settings. Requires team admin or higher privileges."
)
async def update_team(
    team_id: str,
    data: UpdateTeamRequest,
    request: Request,
    team_manager=Depends(get_team_manager)
) -> TeamResponse:
    """
    Update team settings.
    
    Requirements: 2.1, 2.3
    """
    from litellm_custom_enterprise.multi_tenant.manager import TeamNotFoundError
    
    # Get team first to validate access
    team = await team_manager.get_team(team_id, include_budget=False)
    if team is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if team.organization_id != context.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this team"
            )
        if context.role == TenantRole.TEAM_MEMBER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Team admin privileges required"
            )
        if context.role == TenantRole.TEAM_ADMIN:
            if context.team_id and context.team_id != team_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Can only update your own team"
                )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    updated_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Build updates dict
    updates = {}
    if data.team_alias is not None:
        updates["team_alias"] = data.team_alias
    if data.models is not None:
        updates["models"] = data.models
    if data.max_budget is not None:
        updates["max_budget"] = data.max_budget
    if data.soft_budget is not None:
        updates["soft_budget"] = data.soft_budget
    if data.budget_duration is not None:
        updates["budget_duration"] = data.budget_duration
    if data.tpm_limit is not None:
        updates["tpm_limit"] = data.tpm_limit
    if data.rpm_limit is not None:
        updates["rpm_limit"] = data.rpm_limit
    if data.metadata is not None:
        updates["metadata"] = data.metadata
    if data.blocked is not None:
        updates["blocked"] = data.blocked
    
    try:
        team = await team_manager.update_team(
            team_id=team_id,
            updates=updates,
            updated_by=updated_by
        )
        
        return TeamResponse(
            team_id=team.team_id,
            team_alias=team.team_alias,
            organization_id=team.organization_id,
            budget_id=team.budget_id,
            models=team.models or [],
            spend=team.spend or 0.0,
            metadata=team.metadata if isinstance(team.metadata, dict) else None
        )
    except TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    except Exception as e:
        logger.exception(f"Failed to update team: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update team"
        )


@router.delete(
    "/team/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete team",
    description="Delete a team and all associated resources. Requires org admin privileges."
)
async def delete_team(
    team_id: str,
    request: Request,
    team_manager=Depends(get_team_manager)
) -> None:
    """
    Delete team with cascade.
    
    Requirements: 2.1
    """
    from litellm_custom_enterprise.multi_tenant.manager import TeamNotFoundError
    
    # Get team first to validate access
    team = await team_manager.get_team(team_id, include_budget=False)
    if team is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    
    # Validate tenant access - only org admin can delete teams
    context = get_tenant_context_from_request(request)
    if context:
        if team.organization_id != context.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this team"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    deleted_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    try:
        await team_manager.delete_team(
            team_id=team_id,
            deleted_by=deleted_by
        )
    except TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    except Exception as e:
        logger.exception(f"Failed to delete team: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete team"
        )


@router.get(
    "/team/list",
    response_model=ListResponse,
    summary="List teams",
    description="List teams with optional filters and pagination."
)
async def list_teams(
    request: Request,
    organization_id: Optional[str] = Query(None, description="Filter by organization"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    alias: Optional[str] = Query(None, description="Filter by alias (partial match)"),
    team_manager=Depends(get_team_manager)
) -> ListResponse:
    """
    List teams with filters.
    
    Requirements: 2.1, 2.2
    """
    # Apply tenant filter
    context = get_tenant_context_from_request(request)
    if context:
        # Override organization_id with tenant's org
        organization_id = context.organization_id
    
    # Build filters
    filters = {}
    if alias:
        filters["team_alias"] = alias
    
    try:
        teams = await team_manager.list_teams(
            organization_id=organization_id,
            filters=filters if filters else None,
            include_budget=True,
            page=page,
            page_size=page_size
        )
        
        items = [
            TeamResponse(
                team_id=team.team_id,
                team_alias=team.team_alias,
                organization_id=team.organization_id,
                budget_id=team.budget_id,
                models=team.models or [],
                spend=team.spend or 0.0,
                metadata=team.metadata if isinstance(team.metadata, dict) else None
            )
            for team in teams
        ]
        
        return ListResponse(
            items=items,
            total=len(items),
            page=page,
            page_size=page_size
        )
    except Exception as e:
        logger.exception(f"Failed to list teams: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list teams"
        )



# ============================================================================
# Membership Endpoints
# Requirements: 3.7
# ============================================================================

@router.post(
    "/organization/{organization_id}/member/add",
    response_model=MembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add member to organization",
    description="Add a user to an organization with a specified role. Requires org admin privileges."
)
async def add_organization_member(
    organization_id: str,
    data: AddMemberRequest,
    request: Request,
    user_manager=Depends(get_user_manager)
) -> MembershipResponse:
    """
    Add a member to an organization.
    
    Requirements: 3.1, 3.2, 3.4
    """
    from litellm_custom_enterprise.multi_tenant.manager import (
        OrganizationNotFoundError,
        UserNotFoundError,
        OrganizationMembershipAlreadyExistsError,
    )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this organization"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    added_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Parse role
    try:
        role = TenantRole(data.role)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role: {data.role}. Must be one of: org_admin, team_admin, team_member"
        )
    
    # Build budget config
    budget_config = {}
    if data.max_budget is not None:
        budget_config["max_budget"] = data.max_budget
    if data.soft_budget is not None:
        budget_config["soft_budget"] = data.soft_budget
    if data.budget_duration is not None:
        budget_config["budget_duration"] = data.budget_duration
    if data.tpm_limit is not None:
        budget_config["tpm_limit"] = data.tpm_limit
    if data.rpm_limit is not None:
        budget_config["rpm_limit"] = data.rpm_limit
    
    try:
        membership = await user_manager.add_user_to_organization(
            organization_id=organization_id,
            user_id=data.user_id,
            role=role,
            budget_config=budget_config if budget_config else None,
            added_by=added_by
        )
        
        return MembershipResponse(
            user_id=membership.user_id,
            organization_id=membership.organization_id,
            role=membership.user_role,
            spend=membership.spend or 0.0,
            budget_id=membership.budget_id
        )
    except OrganizationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {organization_id} not found"
        )
    except UserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {data.user_id} not found"
        )
    except OrganizationMembershipAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User {data.user_id} is already a member of organization {organization_id}"
        )
    except Exception as e:
        logger.exception(f"Failed to add organization member: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add organization member"
        )


@router.delete(
    "/organization/{organization_id}/member/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove member from organization",
    description="Remove a user from an organization. Requires org admin privileges."
)
async def remove_organization_member(
    organization_id: str,
    user_id: str,
    request: Request,
    user_manager=Depends(get_user_manager)
) -> None:
    """
    Remove a member from an organization.
    
    Requirements: 3.1, 3.5
    """
    from litellm_custom_enterprise.multi_tenant.manager import (
        OrganizationNotFoundError,
        OrganizationMembershipNotFoundError,
    )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this organization"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    removed_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    try:
        await user_manager.remove_user_from_organization(
            organization_id=organization_id,
            user_id=user_id,
            removed_by=removed_by
        )
    except OrganizationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {organization_id} not found"
        )
    except OrganizationMembershipNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} is not a member of organization {organization_id}"
        )
    except Exception as e:
        logger.exception(f"Failed to remove organization member: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove organization member"
        )


@router.put(
    "/organization/{organization_id}/member/{user_id}/role",
    response_model=MembershipResponse,
    summary="Update member role in organization",
    description="Update a member's role in an organization. Requires org admin privileges."
)
async def update_organization_member_role(
    organization_id: str,
    user_id: str,
    data: UpdateMemberRoleRequest,
    request: Request,
    user_manager=Depends(get_user_manager)
) -> MembershipResponse:
    """
    Update a member's role in an organization.
    
    Requirements: 3.2
    """
    from litellm_custom_enterprise.multi_tenant.manager import (
        OrganizationNotFoundError,
        OrganizationMembershipNotFoundError,
    )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this organization"
            )
        if context.role != TenantRole.ORG_ADMIN:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organization admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    updated_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Parse role
    try:
        role = TenantRole(data.role)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role: {data.role}. Must be one of: org_admin, team_admin, team_member"
        )
    
    try:
        membership = await user_manager.update_organization_membership_role(
            organization_id=organization_id,
            user_id=user_id,
            new_role=role,
            updated_by=updated_by
        )
        
        return MembershipResponse(
            user_id=membership.user_id,
            organization_id=membership.organization_id,
            role=membership.user_role,
            spend=membership.spend or 0.0,
            budget_id=membership.budget_id
        )
    except OrganizationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {organization_id} not found"
        )
    except OrganizationMembershipNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} is not a member of organization {organization_id}"
        )
    except Exception as e:
        logger.exception(f"Failed to update member role: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update member role"
        )


@router.get(
    "/organization/{organization_id}/members",
    response_model=ListResponse,
    summary="List organization members",
    description="List all members of an organization."
)
async def list_organization_members(
    organization_id: str,
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    role: Optional[str] = Query(None, description="Filter by role"),
    user_manager=Depends(get_user_manager)
) -> ListResponse:
    """
    List organization members.
    
    Requirements: 3.1
    """
    from litellm_custom_enterprise.multi_tenant.manager import OrganizationNotFoundError
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if context.organization_id != organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this organization"
            )
    
    # Parse role filter
    role_filter = None
    if role:
        try:
            role_filter = TenantRole(role)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role: {role}"
            )
    
    try:
        memberships = await user_manager.list_organization_members(
            organization_id=organization_id,
            role_filter=role_filter,
            page=page,
            page_size=page_size
        )
        
        items = [
            MembershipResponse(
                user_id=m.user_id,
                organization_id=m.organization_id,
                role=m.user_role,
                spend=m.spend or 0.0,
                budget_id=m.budget_id
            )
            for m in memberships
        ]
        
        return ListResponse(
            items=items,
            total=len(items),
            page=page,
            page_size=page_size
        )
    except OrganizationNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Organization {organization_id} not found"
        )
    except Exception as e:
        logger.exception(f"Failed to list organization members: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list organization members"
        )


# ============================================================================
# Team Membership Endpoints
# ============================================================================

@router.post(
    "/team/{team_id}/member/add",
    response_model=MembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add member to team",
    description="Add a user to a team. Requires team admin or higher privileges."
)
async def add_team_member(
    team_id: str,
    data: AddMemberRequest,
    request: Request,
    user_manager=Depends(get_user_manager),
    team_manager=Depends(get_team_manager)
) -> MembershipResponse:
    """
    Add a member to a team.
    
    Requirements: 3.1, 3.4
    """
    from litellm_custom_enterprise.multi_tenant.manager import (
        TeamNotFoundError,
        UserNotFoundError,
        TeamMemberAlreadyExistsError,
    )
    
    # Get team to validate access
    team = await team_manager.get_team(team_id, include_budget=False)
    if team is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if team.organization_id != context.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this team"
            )
        if context.role == TenantRole.TEAM_MEMBER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Team admin privileges required"
            )
        if context.role == TenantRole.TEAM_ADMIN:
            if context.team_id and context.team_id != team_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Can only add members to your own team"
                )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    added_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Parse role
    try:
        role = TenantRole(data.role)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role: {data.role}"
        )
    
    # Build budget config
    budget_config = {}
    if data.max_budget is not None:
        budget_config["max_budget"] = data.max_budget
    if data.soft_budget is not None:
        budget_config["soft_budget"] = data.soft_budget
    if data.budget_duration is not None:
        budget_config["budget_duration"] = data.budget_duration
    if data.tpm_limit is not None:
        budget_config["tpm_limit"] = data.tpm_limit
    if data.rpm_limit is not None:
        budget_config["rpm_limit"] = data.rpm_limit
    
    try:
        membership = await user_manager.add_user_to_team(
            team_id=team_id,
            user_id=data.user_id,
            role=role,
            budget_config=budget_config if budget_config else None,
            added_by=added_by
        )
        
        return MembershipResponse(
            user_id=membership.user_id,
            team_id=membership.team_id,
            spend=membership.spend or 0.0,
            budget_id=membership.budget_id
        )
    except TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    except UserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {data.user_id} not found"
        )
    except TeamMemberAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User {data.user_id} is already a member of team {team_id}"
        )
    except Exception as e:
        logger.exception(f"Failed to add team member: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add team member"
        )


@router.delete(
    "/team/{team_id}/member/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove member from team",
    description="Remove a user from a team. Requires team admin or higher privileges."
)
async def remove_team_member(
    team_id: str,
    user_id: str,
    request: Request,
    user_manager=Depends(get_user_manager),
    team_manager=Depends(get_team_manager)
) -> None:
    """
    Remove a member from a team.
    
    Requirements: 3.1, 3.5
    """
    from litellm_custom_enterprise.multi_tenant.manager import (
        TeamNotFoundError,
        TeamMemberNotFoundError,
    )
    
    # Get team to validate access
    team = await team_manager.get_team(team_id, include_budget=False)
    if team is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if team.organization_id != context.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this team"
            )
        if context.role == TenantRole.TEAM_MEMBER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Team admin privileges required"
            )
        if context.role == TenantRole.TEAM_ADMIN:
            if context.team_id and context.team_id != team_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Can only remove members from your own team"
                )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    removed_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    try:
        await user_manager.remove_user_from_team(
            team_id=team_id,
            user_id=user_id,
            removed_by=removed_by
        )
    except TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    except TeamMemberNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} is not a member of team {team_id}"
        )
    except Exception as e:
        logger.exception(f"Failed to remove team member: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to remove team member"
        )


@router.get(
    "/team/{team_id}/members",
    response_model=ListResponse,
    summary="List team members",
    description="List all members of a team."
)
async def list_team_members(
    team_id: str,
    request: Request,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    user_manager=Depends(get_user_manager),
    team_manager=Depends(get_team_manager)
) -> ListResponse:
    """
    List team members.
    
    Requirements: 3.1
    """
    from litellm_custom_enterprise.multi_tenant.manager import TeamNotFoundError
    
    # Get team to validate access
    team = await team_manager.get_team(team_id, include_budget=False)
    if team is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if team.organization_id != context.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this team"
            )
    
    try:
        memberships = await user_manager.list_team_members(
            team_id=team_id,
            page=page,
            page_size=page_size
        )
        
        items = [
            MembershipResponse(
                user_id=m.user_id,
                team_id=m.team_id,
                spend=m.spend or 0.0,
                budget_id=m.budget_id
            )
            for m in memberships
        ]
        
        return ListResponse(
            items=items,
            total=len(items),
            page=page,
            page_size=page_size
        )
    except TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    except Exception as e:
        logger.exception(f"Failed to list team members: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list team members"
        )


@router.put(
    "/team/{team_id}/member/{user_id}/budget",
    response_model=MembershipResponse,
    summary="Set team member budget",
    description="Set or update a team member's budget. Requires team admin or higher privileges."
)
async def set_team_member_budget(
    team_id: str,
    user_id: str,
    data: SetBudgetRequest,
    request: Request,
    user_manager=Depends(get_user_manager),
    team_manager=Depends(get_team_manager)
) -> MembershipResponse:
    """
    Set a team member's budget.
    
    Requirements: 3.4, 3.6
    """
    from litellm_custom_enterprise.multi_tenant.manager import (
        TeamNotFoundError,
        TeamMemberNotFoundError,
    )
    
    # Get team to validate access
    team = await team_manager.get_team(team_id, include_budget=False)
    if team is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        if team.organization_id != context.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to this team"
            )
        if context.role == TenantRole.TEAM_MEMBER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Team admin privileges required"
            )
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    updated_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    # Build budget config
    budget_config = {}
    if data.max_budget is not None:
        budget_config["max_budget"] = data.max_budget
    if data.soft_budget is not None:
        budget_config["soft_budget"] = data.soft_budget
    if data.budget_duration is not None:
        budget_config["budget_duration"] = data.budget_duration
    if data.tpm_limit is not None:
        budget_config["tpm_limit"] = data.tpm_limit
    if data.rpm_limit is not None:
        budget_config["rpm_limit"] = data.rpm_limit
    
    try:
        membership = await user_manager.set_user_budget_in_team(
            team_id=team_id,
            user_id=user_id,
            budget_config=budget_config,
            updated_by=updated_by
        )
        
        return MembershipResponse(
            user_id=membership.user_id,
            team_id=membership.team_id,
            spend=membership.spend or 0.0,
            budget_id=membership.budget_id
        )
    except TeamNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team {team_id} not found"
        )
    except TeamMemberNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User {user_id} is not a member of team {team_id}"
        )
    except Exception as e:
        logger.exception(f"Failed to set team member budget: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to set team member budget"
        )
