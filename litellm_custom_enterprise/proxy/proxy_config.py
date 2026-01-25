"""
Custom Enterprise Proxy Configuration

This module provides the CustomEnterpriseProxyConfig class that follows
the original EnterpriseProxyConfig pattern for loading enterprise
configuration from general_settings.

The configuration is loaded during proxy startup and integrates with
LiteLLM's configuration loading system.

Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6
"""

import logging
import os
from typing import Any, Dict, List, Optional

# Configure logging
logger = logging.getLogger(__name__)


class CustomEnterpriseProxyConfig:
    """
    Configuration loader for custom enterprise module.
    
    Follows the original EnterpriseProxyConfig pattern with load methods
    (not dataclass). Configuration is loaded from general_settings dictionary
    with environment variable fallback support.
    
    This class is instantiated once during proxy startup and its
    load_custom_enterprise_config method is called with general_settings.
    
    Attributes:
        multi_tenant_settings: Multi-tenant configuration
        sso_settings: SSO/authentication configuration
        billing_settings: Billing and cost tracking configuration
        rate_limit_settings: Rate limiting configuration
        audit_settings: Audit logging configuration
        guardrail_settings: Guardrail configuration
        
    Requirements: 9.1, 9.5
    """
    
    def __init__(self):
        """Initialize the configuration with default values."""
        # Feature settings (populated by load methods)
        self.multi_tenant_settings: Optional[Dict[str, Any]] = None
        self.sso_settings: Optional[Dict[str, Any]] = None
        self.billing_settings: Optional[Dict[str, Any]] = None
        self.rate_limit_settings: Optional[Dict[str, Any]] = None
        self.audit_settings: Optional[Dict[str, Any]] = None
        self.guardrail_settings: Optional[Dict[str, Any]] = None
        
        # Feature enabled flags
        self.multi_tenant_enabled: bool = False
        self.sso_enabled: bool = False
        self.billing_enabled: bool = False
        self.rate_limiting_enabled: bool = False
        self.audit_enabled: bool = False
        self.guardrails_enabled: bool = False
        self.secrets_enabled: bool = False
        
        # Initialized handlers (set during setup)
        self._handlers: Dict[str, Any] = {}
        self._callbacks: List[Any] = []
        self._hooks: List[Any] = []

    async def load_custom_enterprise_config(
        self,
        general_settings: Dict[str, Any]
    ) -> None:
        """
        Load enterprise configuration from general_settings.
        
        Called by proxy_server.py during startup. Loads all enterprise
        feature configurations and calls setup methods for each feature.
        
        Args:
            general_settings: Dict from config.yaml general_settings section
            
        Requirements: 9.2, 9.3
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
        
        verbose_logger.info("Loading custom enterprise configuration...")
        
        # Load custom enterprise settings from general_settings
        custom_enterprise_settings = general_settings.get(
            "custom_enterprise_settings", {}
        )
        
        # Load multi-tenant settings
        self.multi_tenant_settings = await self._load_multi_tenant_settings(
            custom_enterprise_settings.get("multi_tenant", {}),
            general_settings
        )
        if self.multi_tenant_settings.get("enabled"):
            self.multi_tenant_enabled = True
            await self._setup_multi_tenant(self.multi_tenant_settings)
        
        # Load SSO settings
        self.sso_settings = await self._load_sso_settings(
            custom_enterprise_settings.get("sso", {}),
            general_settings
        )
        if self.sso_settings.get("enabled"):
            self.sso_enabled = True
            await self._setup_sso(self.sso_settings)
        
        # Load billing settings
        self.billing_settings = await self._load_billing_settings(
            custom_enterprise_settings.get("billing", {}),
            general_settings
        )
        if self.billing_settings.get("enabled"):
            self.billing_enabled = True
            await self._setup_billing(self.billing_settings)
        
        # Load rate limiting settings
        self.rate_limit_settings = await self._load_rate_limit_settings(
            custom_enterprise_settings.get("rate_limiting", {}),
            general_settings
        )
        if self.rate_limit_settings.get("enabled"):
            self.rate_limiting_enabled = True
            await self._setup_rate_limiting(self.rate_limit_settings)
        
        # Load audit settings
        self.audit_settings = await self._load_audit_settings(
            custom_enterprise_settings.get("audit", {}),
            general_settings
        )
        if self.audit_settings.get("enabled"):
            self.audit_enabled = True
            await self._setup_audit(self.audit_settings)
        
        # Load guardrail settings
        self.guardrail_settings = await self._load_guardrail_settings(
            custom_enterprise_settings.get("guardrails", {}),
            general_settings
        )
        if self.guardrail_settings.get("enabled"):
            self.guardrails_enabled = True
            await self._setup_guardrails(self.guardrail_settings)
        
        # Load secrets settings
        secrets_settings = await self._load_secrets_settings(
            custom_enterprise_settings.get("secrets", {}),
            general_settings
        )
        if secrets_settings.get("enabled"):
            self.secrets_enabled = True
            await self._setup_secrets(secrets_settings)
        
        verbose_logger.info(
            f"Custom enterprise configuration loaded: "
            f"multi_tenant={self.multi_tenant_enabled}, "
            f"sso={self.sso_enabled}, "
            f"billing={self.billing_enabled}, "
            f"rate_limiting={self.rate_limiting_enabled}, "
            f"audit={self.audit_enabled}, "
            f"guardrails={self.guardrails_enabled}, "
            f"secrets={self.secrets_enabled}"
        )


    # =========================================================================
    # Environment Variable Support (Requirement 9.4)
    # =========================================================================
    # 
    # The following environment variables are supported as fallbacks when
    # values are not provided in general_settings:
    #
    # Multi-Tenant Settings:
    #   CUSTOM_ENTERPRISE_MULTI_TENANT_ENABLED - Enable multi-tenant features
    #   CUSTOM_ENTERPRISE_DEFAULT_TENANT_ID - Default tenant ID
    #
    # SSO Settings:
    #   CUSTOM_ENTERPRISE_SSO_ENABLED - Enable SSO
    #   CUSTOM_ENTERPRISE_ENTRA_TENANT_ID - Azure Entra tenant ID
    #   CUSTOM_ENTERPRISE_ENTRA_CLIENT_ID - Azure Entra client ID
    #   CUSTOM_ENTERPRISE_ENTRA_CLIENT_SECRET - Azure Entra client secret
    #   CUSTOM_ENTERPRISE_ENTRA_REDIRECT_URI - OAuth redirect URI
    #
    # Billing Settings:
    #   CUSTOM_ENTERPRISE_BILLING_ENABLED - Enable billing
    #   CUSTOM_ENTERPRISE_DEFAULT_BUDGET - Default budget limit
    #   CUSTOM_ENTERPRISE_BUDGET_ALERT_THRESHOLD - Budget alert threshold (0-1)
    #
    # Rate Limiting Settings:
    #   CUSTOM_ENTERPRISE_RATE_LIMITING_ENABLED - Enable rate limiting
    #   CUSTOM_ENTERPRISE_DEFAULT_RPM - Default requests per minute
    #   CUSTOM_ENTERPRISE_DEFAULT_TPM - Default tokens per minute
    #   CUSTOM_ENTERPRISE_REDIS_HOST - Redis host for rate limiting
    #   CUSTOM_ENTERPRISE_REDIS_PORT - Redis port
    #   CUSTOM_ENTERPRISE_REDIS_PASSWORD - Redis password
    #
    # Audit Settings:
    #   CUSTOM_ENTERPRISE_AUDIT_ENABLED - Enable audit logging
    #   CUSTOM_ENTERPRISE_AUDIT_RETENTION_DAYS - Audit log retention in days
    #
    # Guardrail Settings:
    #   CUSTOM_ENTERPRISE_GUARDRAILS_ENABLED - Enable guardrails
    #   CUSTOM_ENTERPRISE_SECRET_DETECTION_ENABLED - Enable secret detection
    #
    # Secrets Settings:
    #   CUSTOM_ENTERPRISE_SECRETS_ENABLED - Enable secrets management
    #   CUSTOM_ENTERPRISE_SECRET_MANAGER_TYPE - Secret manager type (aws/vault)
    #   CUSTOM_ENTERPRISE_AWS_REGION - AWS region for secrets manager
    #   CUSTOM_ENTERPRISE_VAULT_URL - HashiCorp Vault URL
    #   CUSTOM_ENTERPRISE_VAULT_TOKEN - HashiCorp Vault token
    # =========================================================================

    async def _load_multi_tenant_settings(
        self,
        settings: Dict[str, Any],
        general_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Load multi-tenant settings with environment variable fallback.
        
        Args:
            settings: Multi-tenant settings from custom_enterprise_settings
            general_settings: Full general_settings dictionary
            
        Returns:
            Merged multi-tenant settings
            
        Requirements: 9.3, 9.4
        """
        return {
            "enabled": settings.get(
                "enabled",
                os.getenv("CUSTOM_ENTERPRISE_MULTI_TENANT_ENABLED", "true").lower() == "true"
            ),
            "default_tenant_id": settings.get(
                "default_tenant_id",
                os.getenv("CUSTOM_ENTERPRISE_DEFAULT_TENANT_ID")
            ),
            "tenant_isolation_mode": settings.get(
                "tenant_isolation_mode",
                os.getenv("CUSTOM_ENTERPRISE_TENANT_ISOLATION_MODE", "strict")
            ),
            "allow_cross_tenant_access": settings.get(
                "allow_cross_tenant_access",
                os.getenv("CUSTOM_ENTERPRISE_ALLOW_CROSS_TENANT", "false").lower() == "true"
            ),
        }

    async def _load_sso_settings(
        self,
        settings: Dict[str, Any],
        general_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Load SSO settings with environment variable fallback.
        
        Args:
            settings: SSO settings from custom_enterprise_settings
            general_settings: Full general_settings dictionary
            
        Returns:
            Merged SSO settings
            
        Requirements: 9.3, 9.4
        """
        return {
            "enabled": settings.get(
                "enabled",
                os.getenv("CUSTOM_ENTERPRISE_SSO_ENABLED", "false").lower() == "true"
            ),
            "provider": settings.get(
                "provider",
                os.getenv("CUSTOM_ENTERPRISE_SSO_PROVIDER", "entra")
            ),
            "entra_tenant_id": settings.get(
                "entra_tenant_id",
                os.getenv("CUSTOM_ENTERPRISE_ENTRA_TENANT_ID")
            ),
            "entra_client_id": settings.get(
                "entra_client_id",
                os.getenv("CUSTOM_ENTERPRISE_ENTRA_CLIENT_ID")
            ),
            "entra_client_secret": settings.get(
                "entra_client_secret",
                os.getenv("CUSTOM_ENTERPRISE_ENTRA_CLIENT_SECRET")
            ),
            "entra_redirect_uri": settings.get(
                "entra_redirect_uri",
                os.getenv("CUSTOM_ENTERPRISE_ENTRA_REDIRECT_URI")
            ),
            "auto_create_users": settings.get(
                "auto_create_users",
                os.getenv("CUSTOM_ENTERPRISE_SSO_AUTO_CREATE_USERS", "true").lower() == "true"
            ),
            "default_team_id": settings.get(
                "default_team_id",
                os.getenv("CUSTOM_ENTERPRISE_SSO_DEFAULT_TEAM_ID")
            ),
        }

    async def _load_billing_settings(
        self,
        settings: Dict[str, Any],
        general_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Load billing settings with environment variable fallback.
        
        Args:
            settings: Billing settings from custom_enterprise_settings
            general_settings: Full general_settings dictionary
            
        Returns:
            Merged billing settings
            
        Requirements: 9.3, 9.4
        """
        default_budget_str = os.getenv("CUSTOM_ENTERPRISE_DEFAULT_BUDGET")
        default_budget = float(default_budget_str) if default_budget_str else None
        
        alert_threshold_str = os.getenv("CUSTOM_ENTERPRISE_BUDGET_ALERT_THRESHOLD", "0.8")
        alert_threshold = float(alert_threshold_str)
        
        return {
            "enabled": settings.get(
                "enabled",
                os.getenv("CUSTOM_ENTERPRISE_BILLING_ENABLED", "true").lower() == "true"
            ),
            "default_budget": settings.get("default_budget", default_budget),
            "budget_alert_threshold": settings.get(
                "budget_alert_threshold",
                alert_threshold
            ),
            "cost_tracking_enabled": settings.get(
                "cost_tracking_enabled",
                os.getenv("CUSTOM_ENTERPRISE_COST_TRACKING_ENABLED", "true").lower() == "true"
            ),
            "currency": settings.get(
                "currency",
                os.getenv("CUSTOM_ENTERPRISE_BILLING_CURRENCY", "USD")
            ),
        }

    async def _load_rate_limit_settings(
        self,
        settings: Dict[str, Any],
        general_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Load rate limiting settings with environment variable fallback.
        
        Args:
            settings: Rate limiting settings from custom_enterprise_settings
            general_settings: Full general_settings dictionary
            
        Returns:
            Merged rate limiting settings
            
        Requirements: 9.3, 9.4
        """
        default_rpm_str = os.getenv("CUSTOM_ENTERPRISE_DEFAULT_RPM")
        default_rpm = int(default_rpm_str) if default_rpm_str else None
        
        default_tpm_str = os.getenv("CUSTOM_ENTERPRISE_DEFAULT_TPM")
        default_tpm = int(default_tpm_str) if default_tpm_str else None
        
        redis_port_str = os.getenv("CUSTOM_ENTERPRISE_REDIS_PORT", "6379")
        redis_port = int(redis_port_str)
        
        return {
            "enabled": settings.get(
                "enabled",
                os.getenv("CUSTOM_ENTERPRISE_RATE_LIMITING_ENABLED", "true").lower() == "true"
            ),
            "default_rpm": settings.get("default_rpm", default_rpm),
            "default_tpm": settings.get("default_tpm", default_tpm),
            "redis_host": settings.get(
                "redis_host",
                os.getenv("CUSTOM_ENTERPRISE_REDIS_HOST")
            ),
            "redis_port": settings.get("redis_port", redis_port),
            "redis_password": settings.get(
                "redis_password",
                os.getenv("CUSTOM_ENTERPRISE_REDIS_PASSWORD")
            ),
            "sliding_window_seconds": settings.get(
                "sliding_window_seconds",
                int(os.getenv("CUSTOM_ENTERPRISE_RATE_LIMIT_WINDOW", "60"))
            ),
        }

    async def _load_audit_settings(
        self,
        settings: Dict[str, Any],
        general_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Load audit settings with environment variable fallback.
        
        Args:
            settings: Audit settings from custom_enterprise_settings
            general_settings: Full general_settings dictionary
            
        Returns:
            Merged audit settings
            
        Requirements: 9.3, 9.4
        """
        retention_days_str = os.getenv("CUSTOM_ENTERPRISE_AUDIT_RETENTION_DAYS", "90")
        retention_days = int(retention_days_str)
        
        return {
            "enabled": settings.get(
                "enabled",
                os.getenv("CUSTOM_ENTERPRISE_AUDIT_ENABLED", "true").lower() == "true"
            ),
            "retention_days": settings.get("retention_days", retention_days),
            "log_request_body": settings.get(
                "log_request_body",
                os.getenv("CUSTOM_ENTERPRISE_AUDIT_LOG_REQUEST_BODY", "false").lower() == "true"
            ),
            "log_response_body": settings.get(
                "log_response_body",
                os.getenv("CUSTOM_ENTERPRISE_AUDIT_LOG_RESPONSE_BODY", "false").lower() == "true"
            ),
            "sensitive_fields_to_mask": settings.get(
                "sensitive_fields_to_mask",
                ["api_key", "password", "secret", "token"]
            ),
        }

    async def _load_guardrail_settings(
        self,
        settings: Dict[str, Any],
        general_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Load guardrail settings with environment variable fallback.
        
        Args:
            settings: Guardrail settings from custom_enterprise_settings
            general_settings: Full general_settings dictionary
            
        Returns:
            Merged guardrail settings
            
        Requirements: 9.3, 9.4
        """
        return {
            "enabled": settings.get(
                "enabled",
                os.getenv("CUSTOM_ENTERPRISE_GUARDRAILS_ENABLED", "false").lower() == "true"
            ),
            "secret_detection_enabled": settings.get(
                "secret_detection_enabled",
                os.getenv("CUSTOM_ENTERPRISE_SECRET_DETECTION_ENABLED", "true").lower() == "true"
            ),
            "secret_detection_config": settings.get("secret_detection_config", {}),
            "fail_on_detection": settings.get(
                "fail_on_detection",
                os.getenv("CUSTOM_ENTERPRISE_GUARDRAIL_FAIL_ON_DETECTION", "false").lower() == "true"
            ),
        }

    async def _load_secrets_settings(
        self,
        settings: Dict[str, Any],
        general_settings: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Load secrets management settings with environment variable fallback.
        
        Args:
            settings: Secrets settings from custom_enterprise_settings
            general_settings: Full general_settings dictionary
            
        Returns:
            Merged secrets settings
            
        Requirements: 9.3, 9.4
        """
        return {
            "enabled": settings.get(
                "enabled",
                os.getenv("CUSTOM_ENTERPRISE_SECRETS_ENABLED", "false").lower() == "true"
            ),
            "manager_type": settings.get(
                "manager_type",
                os.getenv("CUSTOM_ENTERPRISE_SECRET_MANAGER_TYPE")
            ),
            "aws_region": settings.get(
                "aws_region",
                os.getenv("CUSTOM_ENTERPRISE_AWS_REGION")
            ),
            "vault_url": settings.get(
                "vault_url",
                os.getenv("CUSTOM_ENTERPRISE_VAULT_URL")
            ),
            "vault_token": settings.get(
                "vault_token",
                os.getenv("CUSTOM_ENTERPRISE_VAULT_TOKEN")
            ),
        }


    # =========================================================================
    # Setup Methods
    # =========================================================================

    async def _setup_multi_tenant(self, settings: Dict[str, Any]) -> None:
        """
        Setup multi-tenant features.
        
        Args:
            settings: Multi-tenant settings
            
        Requirements: 9.2
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
            
        verbose_logger.debug(f"Setting up multi-tenant with settings: {settings}")
        # Multi-tenant setup is handled by the hooks system
        # The TenantManager is initialized in CustomEnterpriseHooks

    async def _setup_sso(self, settings: Dict[str, Any]) -> None:
        """
        Setup SSO integration.
        
        Args:
            settings: SSO settings
            
        Requirements: 9.2
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
            
        verbose_logger.debug(f"Setting up SSO with provider: {settings.get('provider')}")
        
        if settings.get("provider") == "entra":
            # Validate required Entra settings
            required_fields = ["entra_tenant_id", "entra_client_id"]
            missing = [f for f in required_fields if not settings.get(f)]
            if missing:
                verbose_logger.warning(
                    f"SSO enabled but missing required fields: {missing}"
                )

    async def _setup_billing(self, settings: Dict[str, Any]) -> None:
        """
        Setup billing and cost tracking.
        
        Args:
            settings: Billing settings
            
        Requirements: 9.2
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
            
        verbose_logger.debug(f"Setting up billing with settings: {settings}")
        # Billing setup is handled by the CostTracker callback

    async def _setup_rate_limiting(self, settings: Dict[str, Any]) -> None:
        """
        Setup rate limiting.
        
        Args:
            settings: Rate limiting settings
            
        Requirements: 9.2
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
            
        verbose_logger.debug(f"Setting up rate limiting with settings: {settings}")
        
        # Validate Redis configuration if rate limiting is enabled
        if not settings.get("redis_host"):
            verbose_logger.warning(
                "Rate limiting enabled but no Redis host configured. "
                "Rate limiting will use in-memory storage (not recommended for production)."
            )

    async def _setup_audit(self, settings: Dict[str, Any]) -> None:
        """
        Setup audit logging.
        
        Args:
            settings: Audit settings
            
        Requirements: 9.2
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
            
        verbose_logger.debug(f"Setting up audit logging with settings: {settings}")
        # Audit logging setup is handled by the AuditLogger

    async def _setup_guardrails(self, settings: Dict[str, Any]) -> None:
        """
        Setup guardrails.
        
        Args:
            settings: Guardrail settings
            
        Requirements: 9.2
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
            
        verbose_logger.debug(f"Setting up guardrails with settings: {settings}")
        
        if settings.get("secret_detection_enabled"):
            try:
                from litellm_custom_enterprise.guardrails.secret_detection import (
                    CustomSecretDetection,
                )
                verbose_logger.info("Secret detection guardrail available")
            except ImportError as e:
                verbose_logger.warning(
                    f"Secret detection enabled but module not available: {e}"
                )

    async def _setup_secrets(self, settings: Dict[str, Any]) -> None:
        """
        Setup secrets management.
        
        Args:
            settings: Secrets settings
            
        Requirements: 9.2
        """
        try:
            from litellm._logging import verbose_logger
        except ImportError:
            verbose_logger = logger
            
        verbose_logger.debug(f"Setting up secrets management with settings: {settings}")
        
        manager_type = settings.get("manager_type")
        if manager_type == "aws":
            if not settings.get("aws_region"):
                verbose_logger.warning(
                    "AWS secrets manager enabled but no region configured"
                )
        elif manager_type == "vault":
            if not settings.get("vault_url"):
                verbose_logger.warning(
                    "HashiCorp Vault enabled but no URL configured"
                )

    # =========================================================================
    # Utility Methods
    # =========================================================================

    def get_enabled_features(self) -> Dict[str, bool]:
        """
        Get a dictionary of enabled features.
        
        Returns:
            Dictionary mapping feature names to enabled status
        """
        return {
            "multi_tenant": self.multi_tenant_enabled,
            "sso": self.sso_enabled,
            "billing": self.billing_enabled,
            "rate_limiting": self.rate_limiting_enabled,
            "audit": self.audit_enabled,
            "guardrails": self.guardrails_enabled,
            "secrets": self.secrets_enabled,
        }

    def is_feature_enabled(self, feature: str) -> bool:
        """
        Check if a specific feature is enabled.
        
        Args:
            feature: Feature name (multi_tenant, sso, billing, etc.)
            
        Returns:
            True if feature is enabled, False otherwise
        """
        return self.get_enabled_features().get(feature, False)

    @staticmethod
    def get_custom_docs_description() -> Optional[str]:
        """
        Get custom documentation description if configured.
        
        Returns:
            Custom docs description or None
            
        Requirements: 9.5 (follows EnterpriseProxyConfig pattern)
        """
        try:
            from litellm.proxy.proxy_server import premium_user
            
            if premium_user:
                return os.getenv("CUSTOM_ENTERPRISE_DOCS_DESCRIPTION")
        except ImportError:
            pass
        
        return None
