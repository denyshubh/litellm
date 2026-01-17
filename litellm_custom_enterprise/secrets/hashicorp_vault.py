"""
HashiCorp Vault Integration

Tenant-isolated secret management using HashiCorp Vault.

Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from litellm_custom_enterprise.secrets.base import (
    SecretCache,
    SecretMetadata,
    SecretType,
    SecretWriteResult,
    TenantSecretManager,
)

# Configure logging
logger = logging.getLogger(__name__)


class HashiCorpVaultTenant(TenantSecretManager):
    """
    HashiCorp Vault with tenant isolation.
    
    This implementation provides:
    - Tenant-isolated secret paths using organization ID
    - Token and AppRole authentication
    - KV v2 secrets engine support
    - Secret versioning
    - Optional caching with TTL
    
    Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6
    
    Attributes:
        vault_addr: Vault server address
        auth_method: Authentication method (token, approle)
        mount_point: KV secrets engine mount point
        namespace: Optional Vault namespace
    """
    
    def __init__(
        self,
        vault_addr: str,
        auth_method: str = "token",
        mount_point: str = "secret",
        namespace: Optional[str] = None,
        token: Optional[str] = None,
        role_id: Optional[str] = None,
        secret_id: Optional[str] = None,
        cache_ttl_seconds: Optional[int] = 300
    ):
        """
        Initialize HashiCorp Vault client.
        
        Args:
            vault_addr: Vault server address (e.g., https://vault.example.com:8200).
            auth_method: Authentication method ("token" or "approle").
            mount_point: KV secrets engine mount point.
            namespace: Optional Vault namespace (Enterprise feature).
            token: Vault token (for token auth).
            role_id: AppRole role ID (for approle auth).
            secret_id: AppRole secret ID (for approle auth).
            cache_ttl_seconds: Cache TTL (None to disable caching).
        """
        self.vault_addr = vault_addr.rstrip("/")
        self.auth_method = auth_method
        self.mount_point = mount_point
        self.namespace = namespace
        self._token = token
        self._role_id = role_id
        self._secret_id = secret_id
        
        # Initialize cache if TTL provided
        self._cache = SecretCache(cache_ttl_seconds) if cache_ttl_seconds else None
        
        # HTTP client
        self._http_client = None
    
    async def _get_http_client(self):
        """Get or create async HTTP client."""
        if self._http_client is None:
            try:
                import httpx
                self._http_client = httpx.AsyncClient(
                    timeout=30.0,
                    verify=True
                )
            except ImportError:
                raise ImportError(
                    "httpx is required for HashiCorp Vault. "
                    "Install with: pip install httpx"
                )
        return self._http_client
    
    async def _get_token(self) -> str:
        """
        Get or refresh Vault token.
        
        Requirements: 14.2
        
        Returns:
            Valid Vault token.
        """
        if self._token:
            return self._token
        
        if self.auth_method == "approle":
            return await self._authenticate_approle()
        
        raise ValueError("No authentication method configured")
    
    async def _authenticate_approle(self) -> str:
        """
        Authenticate using AppRole.
        
        Requirements: 14.2
        
        Returns:
            Vault token from AppRole authentication.
        """
        if not self._role_id or not self._secret_id:
            raise ValueError("AppRole requires role_id and secret_id")
        
        client = await self._get_http_client()
        
        url = f"{self.vault_addr}/v1/auth/approle/login"
        headers = {}
        if self.namespace:
            headers["X-Vault-Namespace"] = self.namespace
        
        response = await client.post(
            url,
            json={
                "role_id": self._role_id,
                "secret_id": self._secret_id
            },
            headers=headers
        )
        
        if response.status_code == 200:
            data = response.json()
            self._token = data["auth"]["client_token"]
            return self._token
        
        raise ValueError(f"AppRole authentication failed: {response.text}")
    
    def _get_secret_path(self, organization_id: str, secret_name: str) -> str:
        """
        Generate tenant-isolated secret path for KV v2.
        
        Requirements: 14.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            Full Vault path for the secret.
        """
        return f"{self.mount_point}/data/organizations/{organization_id}/{secret_name}"
    
    def _get_metadata_path(self, organization_id: str, secret_name: str) -> str:
        """Get metadata path for KV v2."""
        return f"{self.mount_point}/metadata/organizations/{organization_id}/{secret_name}"
    
    def _get_list_path(self, organization_id: str) -> str:
        """Get list path for KV v2."""
        return f"{self.mount_point}/metadata/organizations/{organization_id}"
    
    def _get_cache_key(self, organization_id: str, secret_name: str) -> str:
        """Generate cache key for a secret."""
        return f"vault:{organization_id}:{secret_name}"
    
    async def _make_request(
        self,
        method: str,
        path: str,
        json_data: Optional[Dict] = None
    ) -> Optional[Dict]:
        """Make authenticated request to Vault."""
        client = await self._get_http_client()
        token = await self._get_token()
        
        url = f"{self.vault_addr}/v1/{path}"
        headers = {"X-Vault-Token": token}
        if self.namespace:
            headers["X-Vault-Namespace"] = self.namespace
        
        if method == "GET":
            response = await client.get(url, headers=headers)
        elif method == "POST":
            response = await client.post(url, headers=headers, json=json_data)
        elif method == "DELETE":
            response = await client.delete(url, headers=headers)
        elif method == "LIST":
            response = await client.request("LIST", url, headers=headers)
        else:
            raise ValueError(f"Unsupported method: {method}")
        
        if response.status_code == 200:
            return response.json()
        elif response.status_code == 404:
            return None
        else:
            raise Exception(f"Vault request failed: {response.status_code} - {response.text}")
    
    async def read_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> Optional[str]:
        """
        Read secret from Vault KV v2.
        
        Requirements: 14.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            The secret value if found, None otherwise.
        """
        # Check cache first
        if self._cache:
            cache_key = self._get_cache_key(organization_id, secret_name)
            cached = self._cache.get(cache_key)
            if cached is not None:
                logger.debug(f"Cache hit for secret: {secret_name}")
                return cached
        
        path = self._get_secret_path(organization_id, secret_name)
        
        try:
            response = await self._make_request("GET", path)
            
            if response is None:
                return None
            
            # KV v2 response structure
            data = response.get("data", {}).get("data", {})
            value = data.get("value")
            
            # Cache the value
            if self._cache and value:
                cache_key = self._get_cache_key(organization_id, secret_name)
                self._cache.set(cache_key, value)
            
            return value
            
        except Exception as e:
            logger.exception(f"Failed to read secret from Vault: {e}")
            raise
    
    async def write_secret(
        self,
        organization_id: str,
        secret_name: str,
        secret_value: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> SecretWriteResult:
        """
        Write secret to Vault KV v2.
        
        Requirements: 14.1, 14.3
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
            secret_value: The secret value.
            metadata: Optional metadata.
        
        Returns:
            SecretWriteResult with version info.
        """
        path = self._get_secret_path(organization_id, secret_name)
        
        # Check if secret exists
        existing = await self.read_secret(organization_id, secret_name)
        
        # Build data payload
        data = {
            "value": secret_value,
            "organization_id": organization_id,
            "updated_at": datetime.utcnow().isoformat()
        }
        
        if metadata:
            if "secret_type" in metadata:
                data["secret_type"] = str(metadata["secret_type"])
            if "provider" in metadata:
                data["provider"] = metadata["provider"]
            if "description" in metadata:
                data["description"] = metadata["description"]
            if "tags" in metadata:
                data["tags"] = metadata["tags"]
        
        try:
            response = await self._make_request(
                "POST",
                path,
                json_data={"data": data}
            )
            
            # Invalidate cache
            if self._cache:
                cache_key = self._get_cache_key(organization_id, secret_name)
                self._cache.invalidate(cache_key)
            
            version = "1"
            if response and "data" in response:
                version = str(response["data"].get("version", 1))
            
            return SecretWriteResult(
                name=secret_name,
                version=version,
                created=existing is None,
                arn=f"{self.vault_addr}/v1/{path}"
            )
            
        except Exception as e:
            logger.exception(f"Failed to write secret to Vault: {e}")
            raise
    
    async def delete_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> bool:
        """
        Delete secret from Vault KV v2.
        
        Requirements: 14.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            True if deleted, False if not found.
        """
        # Use metadata path for permanent delete
        metadata_path = self._get_metadata_path(organization_id, secret_name)
        
        try:
            # Check if exists first
            existing = await self.read_secret(organization_id, secret_name)
            if existing is None:
                return False
            
            await self._make_request("DELETE", metadata_path)
            
            # Invalidate cache
            if self._cache:
                cache_key = self._get_cache_key(organization_id, secret_name)
                self._cache.invalidate(cache_key)
            
            return True
            
        except Exception as e:
            logger.exception(f"Failed to delete secret from Vault: {e}")
            raise
    
    async def list_secrets(
        self,
        organization_id: str
    ) -> List[SecretMetadata]:
        """
        List secrets for an organization (metadata only).
        
        Requirements: 14.4
        
        Args:
            organization_id: The organization ID.
        
        Returns:
            List of SecretMetadata.
        """
        list_path = self._get_list_path(organization_id)
        secrets: List[SecretMetadata] = []
        
        try:
            response = await self._make_request("LIST", list_path)
            
            if response is None:
                return []
            
            keys = response.get("data", {}).get("keys", [])
            
            for key in keys:
                # Skip directories (end with /)
                if key.endswith("/"):
                    continue
                
                # Get metadata for each secret
                metadata_path = self._get_metadata_path(organization_id, key)
                meta_response = await self._make_request("GET", metadata_path)
                
                if meta_response:
                    meta_data = meta_response.get("data", {})
                    custom_metadata = meta_data.get("custom_metadata", {})
                    
                    # Parse secret type
                    secret_type = SecretType.OTHER
                    if "secret_type" in custom_metadata:
                        try:
                            secret_type = SecretType(custom_metadata["secret_type"])
                        except ValueError:
                            pass
                    
                    secrets.append(SecretMetadata(
                        name=key,
                        secret_type=secret_type,
                        provider=custom_metadata.get("provider"),
                        description=custom_metadata.get("description"),
                        version=str(meta_data.get("current_version", 1)),
                        created_at=meta_data.get("created_time"),
                        updated_at=meta_data.get("updated_time"),
                        tags=custom_metadata.get("tags", {})
                    ))
                else:
                    # Basic metadata if detailed fetch fails
                    secrets.append(SecretMetadata(name=key))
            
            return secrets
            
        except Exception as e:
            logger.exception(f"Failed to list secrets from Vault: {e}")
            raise
    
    async def rotate_secret(
        self,
        organization_id: str,
        secret_name: str,
        new_value: str
    ) -> SecretWriteResult:
        """
        Rotate secret with version tracking.
        
        Requirements: 14.5
        
        Vault KV v2 handles versioning automatically.
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
            new_value: The new secret value.
        
        Returns:
            SecretWriteResult with new version info.
        """
        # Read existing metadata
        existing = await self.read_secret(organization_id, secret_name)
        if existing is None:
            raise ValueError(f"Secret {secret_name} not found")
        
        # Write new value with rotation timestamp
        result = await self.write_secret(
            organization_id,
            secret_name,
            new_value,
            metadata={"last_rotated_at": datetime.utcnow().isoformat()}
        )
        
        return result
    
    async def close(self):
        """Close the HTTP client."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None
