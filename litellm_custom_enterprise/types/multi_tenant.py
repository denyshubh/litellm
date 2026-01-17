"""
Multi-Tenant Type Definitions

Provides Pydantic models for multi-tenant organization and team management.

Requirements: 1.1, 2.1, 3.1, 4.1
"""

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TenantRole(str, Enum):
    """
    Role types for tenant users within organizations and teams.
    
    Defines the hierarchy of permissions:
    - ORG_ADMIN: Full administrative access to the organization
    - TEAM_ADMIN: Administrative access within a specific team
    - TEAM_MEMBER: Standard member access within a team
    
    Requirements: 2.6, 3.2
    """
    ORG_ADMIN = "org_admin"
    TEAM_ADMIN = "team_admin"
    TEAM_MEMBER = "team_member"


class TenantContext(BaseModel):
    """
    Context extracted from an authenticated request for tenant isolation.
    
    This model represents the tenant context that is injected into each
    request by the TenantMiddleware. It contains all information needed
    to enforce tenant isolation and access control.
    
    Attributes:
        organization_id: The unique identifier of the organization
        team_id: The unique identifier of the team (optional)
        user_id: The unique identifier of the authenticated user
        role: The user's role within the tenant context
        ad_groups: List of Azure AD group IDs the user belongs to
    
    Requirements: 4.1, 4.2
    """
    organization_id: str = Field(
        ...,
        description="The unique identifier of the organization"
    )
    team_id: Optional[str] = Field(
        default=None,
        description="The unique identifier of the team (optional)"
    )
    user_id: str = Field(
        ...,
        description="The unique identifier of the authenticated user"
    )
    role: TenantRole = Field(
        ...,
        description="The user's role within the tenant context"
    )
    ad_groups: List[str] = Field(
        default_factory=list,
        description="List of Azure AD group IDs the user belongs to"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "organization_id": "org-123",
                    "team_id": "team-456",
                    "user_id": "user-789",
                    "role": "team_member",
                    "ad_groups": ["group-abc", "group-def"]
                }
            ]
        }
    }


class OrganizationSettings(BaseModel):
    """
    Per-organization configuration settings for enterprise features.
    
    This model stores organization-specific settings including SSO configuration,
    AD group mappings, model access restrictions, and secret management settings.
    
    Attributes:
        organization_id: The unique identifier of the organization
        entra_tenant_id: Microsoft Entra ID tenant ID for SSO
        entra_client_id: Microsoft Entra ID client/application ID
        ad_group_mappings: Mapping of AD group IDs to roles/teams
        default_team_id: Default team for new users without explicit assignment
        allowed_models: List of model names this organization can access
        secret_manager_type: Type of secret manager ("aws" or "vault")
        secret_manager_config: Configuration for the secret manager
    
    Requirements: 1.1, 5.4, 6.5, 15.7
    """
    organization_id: str = Field(
        ...,
        description="The unique identifier of the organization"
    )
    entra_tenant_id: Optional[str] = Field(
        default=None,
        description="Microsoft Entra ID tenant ID for SSO"
    )
    entra_client_id: Optional[str] = Field(
        default=None,
        description="Microsoft Entra ID client/application ID"
    )
    ad_group_mappings: Dict[str, Any] = Field(
        default_factory=dict,
        description="Mapping of AD group IDs to roles/teams"
    )
    default_team_id: Optional[str] = Field(
        default=None,
        description="Default team for new users without explicit assignment"
    )
    allowed_models: List[str] = Field(
        default_factory=list,
        description="List of model names this organization can access"
    )
    secret_manager_type: Optional[str] = Field(
        default=None,
        description="Type of secret manager ('aws' or 'vault')"
    )
    secret_manager_config: Dict[str, Any] = Field(
        default_factory=dict,
        description="Configuration for the secret manager"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "organization_id": "org-123",
                    "entra_tenant_id": "tenant-abc",
                    "entra_client_id": "client-xyz",
                    "ad_group_mappings": {
                        "group-admins": {"role": "org_admin"},
                        "group-devs": {"role": "team_member", "team_id": "team-dev"}
                    },
                    "default_team_id": "team-default",
                    "allowed_models": ["gpt-4", "gpt-3.5-turbo"],
                    "secret_manager_type": "aws",
                    "secret_manager_config": {"region": "us-east-1"}
                }
            ]
        }
    }


class TeamSettings(BaseModel):
    """
    Per-team configuration settings.
    
    This model stores team-specific settings that may override or extend
    organization-level settings.
    
    Attributes:
        team_id: The unique identifier of the team
        organization_id: The parent organization's identifier
        allowed_models: List of model names this team can access (subset of org)
        max_budget: Maximum budget for this team
        rate_limit_rpm: Requests per minute limit for this team
        rate_limit_tpm: Tokens per minute limit for this team
    
    Requirements: 2.3, 2.4
    """
    team_id: str = Field(
        ...,
        description="The unique identifier of the team"
    )
    organization_id: str = Field(
        ...,
        description="The parent organization's identifier"
    )
    allowed_models: List[str] = Field(
        default_factory=list,
        description="List of model names this team can access"
    )
    max_budget: Optional[float] = Field(
        default=None,
        description="Maximum budget for this team"
    )
    rate_limit_rpm: Optional[int] = Field(
        default=None,
        description="Requests per minute limit for this team"
    )
    rate_limit_tpm: Optional[int] = Field(
        default=None,
        description="Tokens per minute limit for this team"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "team_id": "team-456",
                    "organization_id": "org-123",
                    "allowed_models": ["gpt-4"],
                    "max_budget": 1000.0,
                    "rate_limit_rpm": 100,
                    "rate_limit_tpm": 50000
                }
            ]
        }
    }


class UserMembership(BaseModel):
    """
    Represents a user's membership in an organization or team.
    
    This model tracks user memberships with their associated roles
    and budget allocations.
    
    Attributes:
        user_id: The unique identifier of the user
        organization_id: The organization the user belongs to
        team_id: The team the user belongs to (optional)
        role: The user's role in this membership context
        budget_allocation: Budget allocated to this user in this context
    
    Requirements: 3.1, 3.2, 3.4
    """
    user_id: str = Field(
        ...,
        description="The unique identifier of the user"
    )
    organization_id: str = Field(
        ...,
        description="The organization the user belongs to"
    )
    team_id: Optional[str] = Field(
        default=None,
        description="The team the user belongs to (optional)"
    )
    role: TenantRole = Field(
        ...,
        description="The user's role in this membership context"
    )
    budget_allocation: Optional[float] = Field(
        default=None,
        description="Budget allocated to this user in this context"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "user_id": "user-789",
                    "organization_id": "org-123",
                    "team_id": "team-456",
                    "role": "team_member",
                    "budget_allocation": 100.0
                }
            ]
        }
    }
