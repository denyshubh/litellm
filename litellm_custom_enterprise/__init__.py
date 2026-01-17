"""
LiteLLM Custom Enterprise Module

A custom enterprise module that extends the open-source LiteLLM proxy with
multi-tenant enterprise features including:

- Multi-tenant organization and team management
- Microsoft Entra ID SSO integration
- Comprehensive cost tracking and budget management
- Rate limiting at multiple entity levels
- Audit logging for security and compliance
- Secret management integration (AWS Secrets Manager, HashiCorp Vault)
- Enhanced dashboard analytics

This module integrates seamlessly with the existing LiteLLM proxy server
architecture through middleware injection, custom callbacks, and extended
API endpoints.

All custom endpoints are prefixed with /custom to distinguish them from
the standard LiteLLM and BerriAI enterprise endpoints.
"""

from litellm_custom_enterprise._version import __version__
from litellm_custom_enterprise.integration import (
    CustomEnterpriseConfig,
    setup_custom_enterprise,
    get_custom_enterprise_routers,
)

__all__ = [
    "__version__",
    # Integration exports
    "CustomEnterpriseConfig",
    "setup_custom_enterprise",
    "get_custom_enterprise_routers",
    # Multi-tenant exports
    "multi_tenant",
    # Auth exports
    "auth",
    # Billing exports
    "billing",
    # Secrets exports
    "secrets",
    # Rate limiting exports
    "rate_limiting",
    # Audit exports
    "audit",
    # Dashboard exports
    "dashboard",
    # Types exports
    "types",
    # Database exports
    "db",
    # Common utilities exports
    "common",
]
