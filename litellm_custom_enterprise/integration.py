"""
LiteLLM Custom Enterprise Integration Module

This module provides the integration layer between the custom enterprise module
and the LiteLLM proxy server. It handles:

- Router registration for all custom enterprise endpoints
- Middleware registration for tenant isolation and rate limiting
- Callback registration for cost tracking and audit logging
- Configuration loading and validation

Usage:
    from litellm_custom_enterprise.integration import setup_custom_enterprise
    
    # In your proxy startup code:
    await setup_custom_enterprise(app, prisma_client, config)

Requirements: 20.1, 20.2, 20.3, 20.5, 20.6, 20.7
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import FastAPI

# Configure logging
logger = logging.getLogger(__name__)

# Global references for middleware and callbacks
_tenant_middleware = None
_rate_limit_middleware = None
_cost_tracker_callback = None
_audit_logger_callback = None


class CustomEnterpriseConfig:
    """Configuration for the custom enterprise module."""
    
    def __init__(
        self,
        enabled: bool = True,
        # Entra ID SSO configuration
        entra_tenant_id: Optional[str] = None,
        entra_client_id: Optional[str] = None,
        entra_client_secret: Optional[str] = None,
        entra_redirect_uri: Optional[str] = None,
        # Secret manager configuration
        secret_manager_type: Optional[str] = None,  # "aws" or "vault"
        aws_region: Optional[str] = None,
        vault_url: Optional[str] = None,
        vault_token: Optional[str] = None,
        # Feature flags
        enable_multi_tenant: bool = True,
        enable_sso: bool = False,
        enable_billing: bool = True,
        enable_rate_limiting: bool = True,
        enable_audit: bool = True,
        enable_secrets: bool = False,
        # Redis configuration (for rate limiting)
        redis_host: Optional[str] = None,
        redis_port: int = 6379,
        redis_password: Optional[str] = None,
    ):
        self.enabled = enabled
        self.entra_tenant_id = entra_tenant_id
        self.entra_client_id = entra_client_id
        self.entra_client_secret = entra_client_secret
        self.entra_redirect_uri = entra_redirect_uri
        self.secret_manager_type = secret_manager_type
        self.aws_region = aws_region
        self.vault_url = vault_url
        self.vault_token = vault_token
        self.enable_multi_tenant = enable_multi_tenant
        self.enable_sso = enable_sso
        self.enable_billing = enable_billing
        self.enable_rate_limiting = enable_rate_limiting
        self.enable_audit = enable_audit
        self.enable_secrets = enable_secrets
        self.redis_host = redis_host
        self.redis_port = redis_port
        self.redis_password = redis_password
    
    @classmethod
    def from_dict(cls, config: Dict[str, Any]) -> "CustomEnterpriseConfig":
        """Create config from dictionary."""
        return cls(
            enabled=config.get("enabled", True),
            entra_tenant_id=config.get("entra_tenant_id"),
            entra_client_id=config.get("entra_client_id"),
            entra_client_secret=config.get("entra_client_secret"),
            entra_redirect_uri=config.get("entra_redirect_uri"),
            secret_manager_type=config.get("secret_manager_type"),
            aws_region=config.get("aws_region"),
            vault_url=config.get("vault_url"),
            vault_token=config.get("vault_token"),
            enable_multi_tenant=config.get("enable_multi_tenant", True),
            enable_sso=config.get("enable_sso", False),
            enable_billing=config.get("enable_billing", True),
            enable_rate_limiting=config.get("enable_rate_limiting", True),
            enable_audit=config.get("enable_audit", True),
            enable_secrets=config.get("enable_secrets", False),
            redis_host=config.get("redis_host"),
            redis_port=config.get("redis_port", 6379),
            redis_password=config.get("redis_password"),
        )


async def setup_custom_enterprise(
    app: FastAPI,
    prisma_client: Any,
    config: Optional[CustomEnterpriseConfig] = None,
    redis_client: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Set up the custom enterprise module with the LiteLLM proxy.
    
    This function initializes handlers for each module. Router registration
    is handled separately in proxy_server.py via get_custom_enterprise_routers().
    
    Args:
        app: The FastAPI application instance.
        prisma_client: The Prisma client for database operations.
        config: Optional configuration for the enterprise module.
        redis_client: Optional Redis client for rate limiting.
    
    Returns:
        Dictionary containing initialized handlers.
    
    Requirements: 20.1, 20.2, 20.3, 20.5, 20.6
    """
    if config is None:
        config = CustomEnterpriseConfig()
    
    if not config.enabled:
        logger.info("Custom enterprise module is disabled")
        return {}
    
    logger.info("Setting up custom enterprise module handlers...")
    
    result = {
        "handlers": {},
        "callbacks": [],
    }
    
    # Initialize audit logger first (used by other modules)
    audit_logger = None
    if config.enable_audit:
        try:
            from litellm_custom_enterprise.audit.endpoints import init_audit_handlers
            audit_logger = init_audit_handlers(prisma_client)
            result["handlers"]["audit_logger"] = audit_logger
            logger.info("Custom enterprise audit module initialized")
        except Exception as e:
            logger.error(f"Failed to initialize audit module: {e}")
    
    # Initialize multi-tenant module
    if config.enable_multi_tenant:
        try:
            from litellm_custom_enterprise.multi_tenant.endpoints import init_managers
            init_managers(prisma_client, audit_logger)
            logger.info("Custom enterprise multi-tenant module initialized")
        except Exception as e:
            logger.error(f"Failed to initialize multi-tenant module: {e}")
    
    # Initialize auth/SSO module
    if config.enable_sso:
        try:
            from litellm_custom_enterprise.auth.endpoints import init_auth_handlers
            entra_config = None
            if config.entra_tenant_id and config.entra_client_id:
                entra_config = {
                    "tenant_id": config.entra_tenant_id,
                    "client_id": config.entra_client_id,
                    "client_secret": config.entra_client_secret,
                    "redirect_uri": config.entra_redirect_uri,
                }
            init_auth_handlers(prisma_client, entra_config, audit_logger)
            logger.info("Custom enterprise auth/SSO module initialized")
        except Exception as e:
            logger.error(f"Failed to initialize auth module: {e}")
    
    # Initialize billing module
    if config.enable_billing:
        try:
            from litellm_custom_enterprise.billing.endpoints import init_billing_handlers
            init_billing_handlers(prisma_client)
            logger.info("Custom enterprise billing module initialized")
        except Exception as e:
            logger.error(f"Failed to initialize billing module: {e}")
    
    # Initialize rate limiting module
    if config.enable_rate_limiting and redis_client:
        try:
            from litellm_custom_enterprise.rate_limiting.endpoints import init_rate_limit_handlers
            init_rate_limit_handlers(redis_client, prisma_client)
            logger.info("Custom enterprise rate limiting module initialized")
        except Exception as e:
            logger.error(f"Failed to initialize rate limiting module: {e}")
    
    # Initialize secrets module
    if config.enable_secrets:
        try:
            from litellm_custom_enterprise.secrets.endpoints import init_secret_manager
            
            secret_manager = None
            if config.secret_manager_type == "aws":
                from litellm_custom_enterprise.secrets.aws_secrets import (
                    AWSSecretsManagerTenant,
                )
                secret_manager = AWSSecretsManagerTenant(
                    region_name=config.aws_region
                )
            elif config.secret_manager_type == "vault":
                from litellm_custom_enterprise.secrets.hashicorp_vault import (
                    HashiCorpVaultTenant,
                )
                secret_manager = HashiCorpVaultTenant(
                    vault_url=config.vault_url,
                    token=config.vault_token
                )
            
            if secret_manager:
                init_secret_manager(secret_manager, audit_logger)
                result["handlers"]["secret_manager"] = secret_manager
                logger.info("Custom enterprise secrets module initialized")
        except Exception as e:
            logger.error(f"Failed to initialize secrets module: {e}")
    
    # Initialize dashboard module (always enabled with billing)
    if config.enable_billing:
        try:
            from litellm_custom_enterprise.dashboard.endpoints import init_dashboard_handlers
            init_dashboard_handlers(prisma_client)
            logger.info("Custom enterprise dashboard module initialized")
        except Exception as e:
            logger.error(f"Failed to initialize dashboard module: {e}")
    
    # Initialize health check module (always enabled)
    try:
        from litellm_custom_enterprise.common.health import init_health_handlers
        init_health_handlers(
            prisma_client=prisma_client,
            redis_client=redis_client,
        )
        logger.info("Custom enterprise health check module initialized")
    except Exception as e:
        logger.error(f"Failed to initialize health check module: {e}")
    
    # Register middleware with FastAPI app (Requirement 20.1)
    await _register_middleware(app, prisma_client, redis_client, config, audit_logger)
    
    # Register callbacks for cost tracking and audit logging (Requirement 20.2)
    callbacks = _register_callbacks(prisma_client, audit_logger, config)
    result["callbacks"] = callbacks
    
    logger.info("Custom enterprise module setup complete")
    
    return result


async def _register_middleware(
    app: FastAPI,
    prisma_client: Any,
    redis_client: Optional[Any],
    config: CustomEnterpriseConfig,
    audit_logger: Optional[Any]
) -> None:
    """
    Register middleware with the FastAPI application.
    
    Middleware order is important:
    1. TenantMiddleware - extracts tenant context (must run first)
    2. RateLimitMiddleware - enforces rate limits (needs tenant context)
    
    Requirements: 20.1
    
    Args:
        app: The FastAPI application instance.
        prisma_client: The Prisma client for database operations.
        redis_client: Optional Redis client for rate limiting.
        config: Enterprise module configuration.
        audit_logger: Optional audit logger for security events.
    """
    global _tenant_middleware, _rate_limit_middleware
    
    # Register TenantMiddleware for tenant isolation
    if config.enable_multi_tenant:
        try:
            from litellm_custom_enterprise.multi_tenant.middleware import TenantMiddleware
            
            _tenant_middleware = TenantMiddleware(
                app=app,
                prisma_client=prisma_client,
                audit_logger=audit_logger,
                enforce_isolation=True
            )
            # Note: Middleware is added via app.add_middleware() but TenantMiddleware
            # inherits from BaseHTTPMiddleware which requires special handling.
            # The middleware is already initialized and will be used when added to app.
            app.add_middleware(
                TenantMiddleware,
                prisma_client=prisma_client,
                audit_logger=audit_logger,
                enforce_isolation=True
            )
            logger.info("TenantMiddleware registered with FastAPI app")
        except Exception as e:
            logger.error(f"Failed to register TenantMiddleware: {e}")
    
    # Register RateLimitMiddleware (requires Redis)
    if config.enable_rate_limiting and redis_client:
        try:
            from litellm_custom_enterprise.rate_limiting.middleware import RateLimitMiddleware
            from litellm_custom_enterprise.rate_limiting.limiter import RateLimiter
            
            # Create rate limiter instance
            rate_limiter = RateLimiter(redis_client=redis_client, prisma_client=prisma_client)
            
            app.add_middleware(
                RateLimitMiddleware,
                rate_limiter=rate_limiter,
                check_rpm=True,
                check_tpm=False  # TPM is tracked post-request via callback
            )
            logger.info("RateLimitMiddleware registered with FastAPI app")
        except Exception as e:
            logger.error(f"Failed to register RateLimitMiddleware: {e}")


def _register_callbacks(
    prisma_client: Any,
    audit_logger: Optional[Any],
    config: CustomEnterpriseConfig
) -> List[Any]:
    """
    Register custom callbacks for cost tracking and audit logging.
    
    These callbacks integrate with LiteLLM's callback system to track
    usage costs and log events.
    
    Requirements: 20.2
    
    Args:
        prisma_client: The Prisma client for database operations.
        audit_logger: Optional audit logger.
        config: Enterprise module configuration.
    
    Returns:
        List of callback instances to register with LiteLLM.
    """
    global _cost_tracker_callback, _audit_logger_callback
    
    callbacks = []
    
    # Register CostTracker callback for cost tracking
    if config.enable_billing:
        try:
            from litellm_custom_enterprise.billing.cost_tracker import CostTracker
            
            _cost_tracker_callback = CostTracker(
                prisma_client=prisma_client,
                audit_logger=audit_logger
            )
            callbacks.append(_cost_tracker_callback)
            logger.info("CostTracker callback registered")
        except Exception as e:
            logger.error(f"Failed to register CostTracker callback: {e}")
    
    # The audit logger is already initialized and used by other modules
    # It can also be registered as a callback if needed for request-level logging
    if config.enable_audit and audit_logger:
        _audit_logger_callback = audit_logger
        # Note: AuditLogger is used directly by other modules, not as a LiteLLM callback
        logger.info("AuditLogger available for callback registration")
    
    return callbacks


def get_custom_enterprise_callbacks() -> List[Any]:
    """
    Get the list of custom enterprise callbacks for LiteLLM registration.
    
    This function returns the callbacks that should be added to
    litellm.callbacks or litellm.success_callback.
    
    Returns:
        List of callback instances.
    
    Example:
        ```python
        import litellm
        from litellm_custom_enterprise.integration import get_custom_enterprise_callbacks
        
        # Add enterprise callbacks to LiteLLM
        for callback in get_custom_enterprise_callbacks():
            litellm.callbacks.append(callback)
        ```
    """
    callbacks = []
    if _cost_tracker_callback:
        callbacks.append(_cost_tracker_callback)
    return callbacks


def get_custom_enterprise_routers():
    """
    Get all custom enterprise routers for registration in proxy_server.py.
    
    Returns:
        Dictionary of router name to router instance.
    """
    routers = {}
    
    try:
        from litellm_custom_enterprise.multi_tenant.endpoints import router as mt_router
        routers["multi_tenant"] = mt_router
    except ImportError:
        pass
    
    try:
        from litellm_custom_enterprise.auth.endpoints import router as auth_router
        routers["auth"] = auth_router
    except ImportError:
        pass
    
    try:
        from litellm_custom_enterprise.billing.endpoints import router as billing_router
        routers["billing"] = billing_router
    except ImportError:
        pass
    
    try:
        from litellm_custom_enterprise.rate_limiting.endpoints import router as rl_router
        routers["rate_limiting"] = rl_router
    except ImportError:
        pass
    
    try:
        from litellm_custom_enterprise.audit.endpoints import router as audit_router
        routers["audit"] = audit_router
    except ImportError:
        pass
    
    try:
        from litellm_custom_enterprise.secrets.endpoints import router as secrets_router
        routers["secrets"] = secrets_router
    except ImportError:
        pass
    
    try:
        from litellm_custom_enterprise.dashboard.endpoints import router as dashboard_router
        routers["dashboard"] = dashboard_router
    except ImportError:
        pass
    
    try:
        from litellm_custom_enterprise.common.health import router as health_router
        routers["health"] = health_router
    except ImportError:
        pass
    
    return routers
