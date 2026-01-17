"""
Authentication Type Definitions

Provides Pydantic models and enums for authentication, authorization,
and RBAC (Role-Based Access Control).

Requirements: 5.2, 5.3, 6.1, 6.2
"""

from enum import Enum
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field


class EntraTokenClaims(BaseModel):
    """
    Claims extracted from a Microsoft Entra ID JWT token.
    
    This model represents the standard and custom claims that can be
    extracted from a validated Entra ID access token or ID token.
    
    Attributes:
        sub: Subject identifier (unique user ID within the tenant)
        oid: Object ID (Azure AD object ID for the user)
        email: User's email address (optional)
        name: User's display name (optional)
        preferred_username: User's preferred username/UPN (optional)
        groups: List of Azure AD group IDs the user belongs to
        roles: List of application roles assigned to the user
        tid: Tenant ID (Azure AD tenant identifier)
        aud: Audience (client ID the token was issued for)
        iss: Issuer (token issuer URL)
        exp: Expiration time (Unix timestamp)
        iat: Issued at time (Unix timestamp)
    
    Requirements: 5.2, 5.3, 6.1
    """
    sub: str = Field(
        ...,
        description="Subject identifier (unique user ID within the tenant)"
    )
    oid: str = Field(
        ...,
        description="Object ID (Azure AD object ID for the user)"
    )
    email: Optional[str] = Field(
        default=None,
        description="User's email address"
    )
    name: Optional[str] = Field(
        default=None,
        description="User's display name"
    )
    preferred_username: Optional[str] = Field(
        default=None,
        description="User's preferred username/UPN"
    )
    groups: List[str] = Field(
        default_factory=list,
        description="List of Azure AD group IDs the user belongs to"
    )
    roles: List[str] = Field(
        default_factory=list,
        description="List of application roles assigned to the user"
    )
    tid: str = Field(
        ...,
        description="Tenant ID (Azure AD tenant identifier)"
    )
    aud: str = Field(
        ...,
        description="Audience (client ID the token was issued for)"
    )
    iss: str = Field(
        ...,
        description="Issuer (token issuer URL)"
    )
    exp: int = Field(
        ...,
        description="Expiration time (Unix timestamp)"
    )
    iat: int = Field(
        ...,
        description="Issued at time (Unix timestamp)"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "sub": "user-sub-123",
                    "oid": "oid-456",
                    "email": "user@example.com",
                    "name": "John Doe",
                    "preferred_username": "john.doe@example.com",
                    "groups": ["group-admins", "group-developers"],
                    "roles": ["Admin", "User"],
                    "tid": "tenant-abc",
                    "aud": "client-xyz",
                    "iss": "https://login.microsoftonline.com/tenant-abc/v2.0",
                    "exp": 1699999999,
                    "iat": 1699996399
                }
            ]
        }
    }


class Permission(str, Enum):
    """
    Enumeration of all permissions in the enterprise RBAC system.
    
    Permissions are organized by resource type:
    - Organization permissions (org:*)
    - Team permissions (team:*)
    - API Key permissions (key:*)
    - Budget permissions (budget:*)
    - Audit permissions (audit:*)
    - Secret permissions (secret:*)
    
    Requirements: 2.6, 3.2
    """
    # Organization permissions
    ORG_READ = "org:read"
    ORG_WRITE = "org:write"
    ORG_DELETE = "org:delete"
    ORG_MANAGE_MEMBERS = "org:manage_members"
    
    # Team permissions
    TEAM_READ = "team:read"
    TEAM_WRITE = "team:write"
    TEAM_DELETE = "team:delete"
    TEAM_MANAGE_MEMBERS = "team:manage_members"
    
    # API Key permissions
    KEY_CREATE = "key:create"
    KEY_READ = "key:read"
    KEY_DELETE = "key:delete"
    
    # Budget permissions
    BUDGET_READ = "budget:read"
    BUDGET_WRITE = "budget:write"
    
    # Audit permissions
    AUDIT_READ = "audit:read"
    
    # Secret permissions
    SECRET_READ = "secret:read"
    SECRET_WRITE = "secret:write"


# Role to permissions mapping
# This defines which permissions each role has
from .multi_tenant import TenantRole

ROLE_PERMISSIONS: Dict[TenantRole, Set[Permission]] = {
    TenantRole.ORG_ADMIN: {
        Permission.ORG_READ,
        Permission.ORG_WRITE,
        Permission.ORG_MANAGE_MEMBERS,
        Permission.TEAM_READ,
        Permission.TEAM_WRITE,
        Permission.TEAM_DELETE,
        Permission.TEAM_MANAGE_MEMBERS,
        Permission.KEY_CREATE,
        Permission.KEY_READ,
        Permission.KEY_DELETE,
        Permission.BUDGET_READ,
        Permission.BUDGET_WRITE,
        Permission.AUDIT_READ,
        Permission.SECRET_READ,
        Permission.SECRET_WRITE,
    },
    TenantRole.TEAM_ADMIN: {
        Permission.TEAM_READ,
        Permission.TEAM_WRITE,
        Permission.TEAM_MANAGE_MEMBERS,
        Permission.KEY_CREATE,
        Permission.KEY_READ,
        Permission.KEY_DELETE,
        Permission.BUDGET_READ,
    },
    TenantRole.TEAM_MEMBER: {
        Permission.TEAM_READ,
        Permission.KEY_CREATE,
        Permission.KEY_READ,
        Permission.BUDGET_READ,
    },
}


class ADGroupMapping(BaseModel):
    """
    Mapping configuration for Azure AD groups to roles and teams.
    
    This model defines how AD group membership translates to internal
    roles and team assignments.
    
    Attributes:
        ad_group_id: The Azure AD group ID or pattern
        organization_id: The organization this mapping belongs to
        role: The role to assign when this group matches (optional)
        team_id: The team to assign when this group matches (optional)
        priority: Priority for conflict resolution (higher = more priority)
        is_pattern: Whether ad_group_id is a wildcard pattern
    
    Requirements: 6.2, 6.3, 6.5, 6.6
    """
    ad_group_id: str = Field(
        ...,
        description="The Azure AD group ID or pattern"
    )
    organization_id: str = Field(
        ...,
        description="The organization this mapping belongs to"
    )
    role: Optional[str] = Field(
        default=None,
        description="The role to assign when this group matches"
    )
    team_id: Optional[str] = Field(
        default=None,
        description="The team to assign when this group matches"
    )
    priority: int = Field(
        default=0,
        description="Priority for conflict resolution (higher = more priority)"
    )
    is_pattern: bool = Field(
        default=False,
        description="Whether ad_group_id is a wildcard pattern"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "ad_group_id": "group-admins-*",
                    "organization_id": "org-123",
                    "role": "org_admin",
                    "team_id": None,
                    "priority": 100,
                    "is_pattern": True
                },
                {
                    "ad_group_id": "group-dev-team",
                    "organization_id": "org-123",
                    "role": "team_member",
                    "team_id": "team-dev",
                    "priority": 50,
                    "is_pattern": False
                }
            ]
        }
    }


class TokenCacheEntry(BaseModel):
    """
    Cache entry for validated JWT tokens.
    
    This model stores validated token claims along with cache metadata
    for efficient token validation.
    
    Attributes:
        claims: The validated token claims
        cached_at: Unix timestamp when the entry was cached
        expires_at: Unix timestamp when the cache entry expires
    
    Requirements: 5.7
    """
    claims: EntraTokenClaims = Field(
        ...,
        description="The validated token claims"
    )
    cached_at: int = Field(
        ...,
        description="Unix timestamp when the entry was cached"
    )
    expires_at: int = Field(
        ...,
        description="Unix timestamp when the cache entry expires"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "claims": {
                        "sub": "user-sub-123",
                        "oid": "oid-456",
                        "tid": "tenant-abc",
                        "aud": "client-xyz",
                        "iss": "https://login.microsoftonline.com/tenant-abc/v2.0",
                        "exp": 1699999999,
                        "iat": 1699996399
                    },
                    "cached_at": 1699996400,
                    "expires_at": 1699999999
                }
            ]
        }
    }


class AuthenticationResult(BaseModel):
    """
    Result of an authentication attempt.
    
    This model encapsulates the result of validating a token or
    authenticating a user.
    
    Attributes:
        success: Whether authentication was successful
        claims: The token claims if successful
        error_code: Error code if authentication failed
        error_message: Human-readable error message if failed
    
    Requirements: 5.2, 5.5
    """
    success: bool = Field(
        ...,
        description="Whether authentication was successful"
    )
    claims: Optional[EntraTokenClaims] = Field(
        default=None,
        description="The token claims if successful"
    )
    error_code: Optional[str] = Field(
        default=None,
        description="Error code if authentication failed"
    )
    error_message: Optional[str] = Field(
        default=None,
        description="Human-readable error message if failed"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "success": True,
                    "claims": {
                        "sub": "user-sub-123",
                        "oid": "oid-456",
                        "tid": "tenant-abc",
                        "aud": "client-xyz",
                        "iss": "https://login.microsoftonline.com/tenant-abc/v2.0",
                        "exp": 1699999999,
                        "iat": 1699996399
                    },
                    "error_code": None,
                    "error_message": None
                },
                {
                    "success": False,
                    "claims": None,
                    "error_code": "token_expired",
                    "error_message": "The token has expired"
                }
            ]
        }
    }
