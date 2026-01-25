"""
Custom Enterprise Proxy Module

This module provides proxy-level components for the custom enterprise module,
including configuration loading, hook registration, and router aggregation.

Usage:
    # Import the aggregated router for registration in proxy_server.py
    from litellm_custom_enterprise.proxy import router
    app.include_router(router)
    
    # Or import the config class for configuration loading
    from litellm_custom_enterprise.proxy import CustomEnterpriseProxyConfig
    config = CustomEnterpriseProxyConfig()
    await config.load_custom_enterprise_config(general_settings)

Requirements: 8.4, 9.1, 9.5, 9.6
"""

from litellm_custom_enterprise.proxy.proxy_config import CustomEnterpriseProxyConfig
from litellm_custom_enterprise.proxy.custom_enterprise_routes import (
    router,
    get_included_routers,
)

__all__ = [
    "CustomEnterpriseProxyConfig",
    "router",
    "get_included_routers",
]
