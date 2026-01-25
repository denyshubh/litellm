"""
Custom Enterprise Routes Aggregation Module

This module provides a single aggregated router for all custom enterprise endpoints.
Following the original enterprise pattern, it uses FastAPI's include_router() to
combine all feature routers into a single router instance.

Usage:
    from litellm_custom_enterprise.proxy.custom_enterprise_routes import router
    
    # In proxy_server.py:
    app.include_router(router)

Requirements: 8.1, 8.2, 8.3, 8.4, 8.6
"""

import logging
from typing import List

from fastapi import APIRouter

# Configure logging
logger = logging.getLogger(__name__)

# Create single aggregated router
router = APIRouter()

# Track which routers were successfully included
_included_routers: List[str] = []


def _include_router_safely(
    feature_router: APIRouter,
    feature_name: str
) -> bool:
    """
    Safely include a feature router with error handling.
    
    Args:
        feature_router: The router to include.
        feature_name: Name of the feature for logging.
    
    Returns:
        True if router was included successfully, False otherwise.
    """
    try:
        router.include_router(feature_router)
        _included_routers.append(feature_name)
        logger.debug(f"Included {feature_name} router")
        return True
    except Exception as e:
        logger.error(f"Failed to include {feature_name} router: {e}")
        return False


# Include multi-tenant router
# Provides: /custom/organization/*, /custom/team/*, /custom/membership/*
try:
    from litellm_custom_enterprise.multi_tenant.endpoints import router as multi_tenant_router
    _include_router_safely(multi_tenant_router, "multi_tenant")
except ImportError as e:
    logger.warning(f"Multi-tenant router not available: {e}")

# Include auth router
# Provides: /custom/sso/*, /custom/ad-mappings/*
try:
    from litellm_custom_enterprise.auth.endpoints import router as auth_router
    _include_router_safely(auth_router, "auth")
except ImportError as e:
    logger.warning(f"Auth router not available: {e}")

# Include billing router
# Provides: /custom/costs/*, /custom/budgets/*, /custom/reports/*
try:
    from litellm_custom_enterprise.billing.endpoints import router as billing_router
    _include_router_safely(billing_router, "billing")
except ImportError as e:
    logger.warning(f"Billing router not available: {e}")

# Include rate limiting router
# Provides: /custom/rate-limits/*
try:
    from litellm_custom_enterprise.rate_limiting.endpoints import router as rate_limiting_router
    _include_router_safely(rate_limiting_router, "rate_limiting")
except ImportError as e:
    logger.warning(f"Rate limiting router not available: {e}")

# Include audit router
# Provides: /custom/audit-logs/*
try:
    from litellm_custom_enterprise.audit.endpoints import router as audit_router
    _include_router_safely(audit_router, "audit")
except ImportError as e:
    logger.warning(f"Audit router not available: {e}")

# Include secrets router
# Provides: /custom/secrets/*
try:
    from litellm_custom_enterprise.secrets.endpoints import router as secrets_router
    _include_router_safely(secrets_router, "secrets")
except ImportError as e:
    logger.warning(f"Secrets router not available: {e}")

# Include dashboard router
# Provides: /custom/dashboard/*
try:
    from litellm_custom_enterprise.dashboard.endpoints import router as dashboard_router
    _include_router_safely(dashboard_router, "dashboard")
except ImportError as e:
    logger.warning(f"Dashboard router not available: {e}")

# Include health router
# Provides: /custom/health/*
try:
    from litellm_custom_enterprise.common.health import router as health_router
    _include_router_safely(health_router, "health")
except ImportError as e:
    logger.warning(f"Health router not available: {e}")


def get_included_routers() -> List[str]:
    """
    Get list of successfully included router names.
    
    Returns:
        List of feature names whose routers were included.
    
    Example:
        >>> get_included_routers()
        ['multi_tenant', 'auth', 'billing', 'rate_limiting', 'audit', 'secrets', 'dashboard', 'health']
    """
    return _included_routers.copy()


# Log summary of included routers
logger.info(f"Custom enterprise routes aggregated: {len(_included_routers)} routers included")


__all__ = ["router", "get_included_routers"]
