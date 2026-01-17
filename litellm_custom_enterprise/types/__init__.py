"""
Types Module

Provides type definitions and Pydantic models for the enterprise module.

Submodules:
- multi_tenant: TenantContext, TenantRole, OrganizationSettings
- auth: EntraTokenClaims, Permission, RBAC types
- billing: BudgetCheckResult, BudgetStatus, BudgetPeriod
- common: EnterpriseErrorResponse and shared types

Requirements: 1.1, 2.1, 3.1, 4.1
"""

# Multi-tenant types
from .multi_tenant import (
    TenantRole,
    TenantContext,
    OrganizationSettings,
    TeamSettings,
    UserMembership,
)

# Auth types
from .auth import (
    EntraTokenClaims,
    Permission,
    ROLE_PERMISSIONS,
    ADGroupMapping,
    TokenCacheEntry,
    AuthenticationResult,
)

# Billing types
from .billing import (
    BudgetPeriod,
    BudgetStatus,
    BudgetCheckResult,
    BudgetConfig,
    CostRecord,
    DailySpendSummary,
    CostReport,
)

# Common types
from .common import (
    EnterpriseErrorResponse,
    ErrorCode,
    HealthStatus,
    ComponentHealth,
    HealthCheckResponse,
    PaginationParams,
    PaginatedResponse,
    DateRange,
)

__all__ = [
    # Multi-tenant types
    "TenantRole",
    "TenantContext",
    "OrganizationSettings",
    "TeamSettings",
    "UserMembership",
    # Auth types
    "EntraTokenClaims",
    "Permission",
    "ROLE_PERMISSIONS",
    "ADGroupMapping",
    "TokenCacheEntry",
    "AuthenticationResult",
    # Billing types
    "BudgetPeriod",
    "BudgetStatus",
    "BudgetCheckResult",
    "BudgetConfig",
    "CostRecord",
    "DailySpendSummary",
    "CostReport",
    # Common types
    "EnterpriseErrorResponse",
    "ErrorCode",
    "HealthStatus",
    "ComponentHealth",
    "HealthCheckResponse",
    "PaginationParams",
    "PaginatedResponse",
    "DateRange",
]
