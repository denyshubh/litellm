"""
Multi-Tenant Module

Provides organization and team-based isolation for enterprise deployments.

Components:
- OrganizationManager: CRUD operations for organizations
- TeamManager: CRUD operations for teams within organizations
- TenantUserManager: User membership and role management
- TenantMiddleware: Request-level tenant isolation enforcement

Requirements: 1.x, 2.x, 3.x, 4.x
"""

from litellm_custom_enterprise.multi_tenant.manager import (
    # Organization management
    OrganizationManager,
    OrganizationNotFoundError,
    OrganizationAlreadyExistsError,
    # Team management
    TeamManager,
    TeamNotFoundError,
    TeamAlreadyExistsError,
    TeamMemberNotFoundError,
    TeamMemberAlreadyExistsError,
    # User management
    TenantUserManager,
    UserNotFoundError,
    OrganizationMembershipNotFoundError,
    OrganizationMembershipAlreadyExistsError,
)

from litellm_custom_enterprise.multi_tenant.middleware import (
    # Middleware
    TenantMiddleware,
    TenantFilter,
    TenantAccessDeniedError,
    TenantContextMissingError,
    # Helper functions
    get_tenant_context,
    require_tenant_context,
    get_tenant_filter,
    require_org_admin,
    require_team_admin,
)

from litellm_custom_enterprise.multi_tenant.endpoints import (
    router,
    init_managers,
)

__all__ = [
    # Organization manager classes
    "OrganizationManager",
    "OrganizationNotFoundError",
    "OrganizationAlreadyExistsError",
    # Team manager classes
    "TeamManager",
    "TeamNotFoundError",
    "TeamAlreadyExistsError",
    "TeamMemberNotFoundError",
    "TeamMemberAlreadyExistsError",
    # User manager classes
    "TenantUserManager",
    "UserNotFoundError",
    "OrganizationMembershipNotFoundError",
    "OrganizationMembershipAlreadyExistsError",
    # Middleware
    "TenantMiddleware",
    "TenantFilter",
    "TenantAccessDeniedError",
    "TenantContextMissingError",
    # Helper functions
    "get_tenant_context",
    "require_tenant_context",
    "get_tenant_filter",
    "require_org_admin",
    "require_team_admin",
    # Endpoints
    "router",
    "init_managers",
]
