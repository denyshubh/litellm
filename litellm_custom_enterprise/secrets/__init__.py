"""
Secrets Module

Provides tenant-aware secret management with external provider integration.

Components:
- TenantSecretManager: Abstract base for tenant-isolated secret management
- AWSSecretsManagerTenant: AWS Secrets Manager integration
- HashiCorpVaultTenant: HashiCorp Vault integration
- SecretManagerFactory: Factory for creating secret managers

Requirements: 13.x, 14.x, 15.x
"""

from typing import Dict, Any

from litellm_custom_enterprise.secrets.base import (
    SecretCache,
    SecretMetadata,
    SecretType,
    SecretWriteResult,
    TenantSecretManager,
)
from litellm_custom_enterprise.secrets.aws_secrets import AWSSecretsManagerTenant
from litellm_custom_enterprise.secrets.hashicorp_vault import HashiCorpVaultTenant
from litellm_custom_enterprise.secrets.endpoints import (
    router,
    init_secret_manager,
)


class SecretManagerFactory:
    """
    Factory for creating tenant-specific secret managers.
    
    Requirements: 15.7
    """
    
    @staticmethod
    def create(
        manager_type: str,
        config: Dict[str, Any]
    ) -> TenantSecretManager:
        """
        Create secret manager based on type.
        
        Args:
            manager_type: Type of manager ("aws" or "vault").
            config: Configuration dictionary.
        
        Returns:
            Configured TenantSecretManager instance.
        
        Raises:
            ValueError: If manager_type is unknown.
        """
        if manager_type == "aws":
            return AWSSecretsManagerTenant(
                region_name=config.get("region_name", "us-east-1"),
                prefix=config.get("prefix", "litellm/enterprise"),
                role_arn=config.get("role_arn"),
                cache_ttl_seconds=config.get("cache_ttl_seconds", 300),
                aws_access_key_id=config.get("aws_access_key_id"),
                aws_secret_access_key=config.get("aws_secret_access_key")
            )
        elif manager_type == "vault":
            return HashiCorpVaultTenant(
                vault_addr=config["vault_addr"],
                auth_method=config.get("auth_method", "token"),
                mount_point=config.get("mount_point", "secret"),
                namespace=config.get("namespace"),
                token=config.get("token"),
                role_id=config.get("role_id"),
                secret_id=config.get("secret_id"),
                cache_ttl_seconds=config.get("cache_ttl_seconds", 300)
            )
        else:
            raise ValueError(f"Unknown secret manager type: {manager_type}")


__all__ = [
    # Base interface
    "TenantSecretManager",
    "SecretCache",
    "SecretMetadata",
    "SecretType",
    "SecretWriteResult",
    # AWS integration
    "AWSSecretsManagerTenant",
    # Vault integration
    "HashiCorpVaultTenant",
    # Factory
    "SecretManagerFactory",
    # Endpoints
    "router",
    "init_secret_manager",
]
