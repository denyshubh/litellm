"""
Base Secret Manager Interface

Abstract base class for tenant-aware secret management.

Requirements: 15.1, 15.2
"""

import logging
from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

# Configure logging
logger = logging.getLogger(__name__)


class SecretType(str, Enum):
    """Types of secrets."""
    API_KEY = "api_key"
    CREDENTIAL = "credential"
    CONFIG = "config"
    CERTIFICATE = "certificate"
    OTHER = "other"


class SecretMetadata(BaseModel):
    """Metadata for a secret (no actual secret value)."""
    name: str = Field(..., description="Secret name")
    secret_type: SecretType = Field(SecretType.OTHER, description="Type of secret")
    provider: Optional[str] = Field(None, description="Provider (openai, anthropic, etc.)")
    description: Optional[str] = Field(None, description="Description")
    version: Optional[str] = Field(None, description="Current version")
    created_at: Optional[datetime] = Field(None, description="Creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    expires_at: Optional[datetime] = Field(None, description="Expiration timestamp")
    last_rotated_at: Optional[datetime] = Field(None, description="Last rotation timestamp")
    tags: Dict[str, str] = Field(default_factory=dict, description="Tags")


class SecretWriteResult(BaseModel):
    """Result of a secret write operation."""
    name: str
    version: str
    created: bool  # True if new, False if updated
    arn: Optional[str] = None  # AWS ARN or Vault path


class TenantSecretManager(ABC):
    """
    Abstract base for tenant-aware secret management.
    
    This class defines the interface for secret managers that provide
    tenant isolation. All secret operations are scoped to an organization.
    
    Requirements: 15.1, 15.2
    """
    
    @abstractmethod
    async def read_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> Optional[str]:
        """
        Read a secret for an organization.
        
        Requirements: 15.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            The secret value if found, None otherwise.
        """
        pass
    
    @abstractmethod
    async def write_secret(
        self,
        organization_id: str,
        secret_name: str,
        secret_value: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> SecretWriteResult:
        """
        Write a secret for an organization.
        
        Requirements: 15.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
            secret_value: The secret value.
            metadata: Optional metadata (type, description, tags).
        
        Returns:
            SecretWriteResult with version info.
        """
        pass
    
    @abstractmethod
    async def delete_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> bool:
        """
        Delete a secret for an organization.
        
        Requirements: 15.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            True if deleted, False if not found.
        """
        pass
    
    @abstractmethod
    async def list_secrets(
        self,
        organization_id: str
    ) -> List[SecretMetadata]:
        """
        List secrets for an organization (metadata only).
        
        Requirements: 15.1
        
        Args:
            organization_id: The organization ID.
        
        Returns:
            List of SecretMetadata (no actual values).
        """
        pass
    
    @abstractmethod
    async def rotate_secret(
        self,
        organization_id: str,
        secret_name: str,
        new_value: str
    ) -> SecretWriteResult:
        """
        Rotate a secret value with version tracking.
        
        Requirements: 15.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
            new_value: The new secret value.
        
        Returns:
            SecretWriteResult with new version info.
        """
        pass
    
    def _get_secret_path(self, organization_id: str, secret_name: str) -> str:
        """
        Generate tenant-isolated secret path.
        
        Requirements: 15.2
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            Full path for the secret.
        """
        # Default implementation - subclasses may override
        return f"organizations/{organization_id}/{secret_name}"


class SecretCache:
    """
    In-memory cache for secrets with TTL.
    
    Requirements: 13.6, 14.6
    """
    
    def __init__(self, default_ttl_seconds: int = 300):
        """
        Initialize the cache.
        
        Args:
            default_ttl_seconds: Default TTL for cached secrets.
        """
        self._cache: Dict[str, tuple] = {}  # key -> (value, expiry)
        self.default_ttl = default_ttl_seconds
    
    def get(self, key: str) -> Optional[str]:
        """Get a cached value if not expired."""
        if key in self._cache:
            value, expiry = self._cache[key]
            if datetime.utcnow() < expiry:
                return value
            # Expired - remove
            del self._cache[key]
        return None
    
    def set(self, key: str, value: str, ttl_seconds: Optional[int] = None) -> None:
        """Set a cached value with TTL."""
        from datetime import timedelta
        ttl = ttl_seconds or self.default_ttl
        expiry = datetime.utcnow() + timedelta(seconds=ttl)
        self._cache[key] = (value, expiry)
    
    def invalidate(self, key: str) -> None:
        """Invalidate a cached value."""
        self._cache.pop(key, None)
    
    def invalidate_prefix(self, prefix: str) -> None:
        """Invalidate all keys with a given prefix."""
        keys_to_remove = [k for k in self._cache if k.startswith(prefix)]
        for key in keys_to_remove:
            del self._cache[key]
    
    def clear(self) -> None:
        """Clear all cached values."""
        self._cache.clear()
