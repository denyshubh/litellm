"""
Authentication Module

Provides Microsoft Entra ID SSO authentication, AD group mapping,
and RBAC (Role-Based Access Control) functionality.

Requirements: 5.1-5.7, 6.1-6.7
"""

from litellm_custom_enterprise.auth.entra_sso import (
    EntraSSOHandler,
    EntraAuthenticationError,
    TokenExpiredError,
    TokenInvalidError,
)
from litellm_custom_enterprise.auth.ad_groups import ADGroupMapper
from litellm_custom_enterprise.auth.rbac import RBACManager, PermissionDeniedError
from litellm_custom_enterprise.auth.endpoints import router as auth_router, init_auth_handlers

__all__ = [
    # SSO Handler
    "EntraSSOHandler",
    "EntraAuthenticationError",
    "TokenExpiredError",
    "TokenInvalidError",
    # AD Group Mapper
    "ADGroupMapper",
    # RBAC
    "RBACManager",
    "PermissionDeniedError",
    # Endpoints
    "auth_router",
    "init_auth_handlers",
]
