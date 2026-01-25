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
architecture through hook injection (CustomLogger-based), custom callbacks,
and extended API endpoints.

Configuration Pattern:
    The recommended pattern follows the original EnterpriseProxyConfig:
    
    ```python
    from litellm_custom_enterprise.proxy import CustomEnterpriseProxyConfig
    
    # In proxy_server.py during startup:
    custom_enterprise_proxy_config = CustomEnterpriseProxyConfig()
    await custom_enterprise_proxy_config.load_custom_enterprise_config(general_settings)
    ```

All custom endpoints are prefixed with /custom to distinguish them from
the standard LiteLLM and BerriAI enterprise endpoints.
"""

from litellm_custom_enterprise._version import __version__
from litellm_custom_enterprise.integration import (
    CustomEnterpriseConfig,  # Legacy, deprecated
    setup_custom_enterprise,
    get_custom_enterprise_routers,
)
from litellm_custom_enterprise.callbacks import CustomCallbackControls

# Import new config pattern
try:
    from litellm_custom_enterprise.proxy.proxy_config import CustomEnterpriseProxyConfig
except ImportError:
    CustomEnterpriseProxyConfig = None  # type: ignore

__all__ = [
    "__version__",
    # Integration exports (new pattern)
    "CustomEnterpriseProxyConfig",
    # Integration exports (legacy pattern)
    "CustomEnterpriseConfig",
    "setup_custom_enterprise",
    "get_custom_enterprise_routers",
    # Callback controls exports
    "CustomCallbackControls",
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
    # Callbacks exports
    "callbacks",
    # Proxy exports
    "proxy",
]
