"""
AWS Secrets Manager Integration

Tenant-isolated secret management using AWS Secrets Manager.

Requirements: 13.1, 13.2, 13.3, 13.4, 13.5, 13.6
"""

import json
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


class AWSSecretsManagerTenant(TenantSecretManager):
    """
    AWS Secrets Manager with tenant isolation.
    
    This implementation provides:
    - Tenant-isolated secret paths using organization ID
    - IAM role-based authentication
    - Secret versioning and rotation
    - Optional caching with TTL
    
    Requirements: 13.1, 13.2, 13.3, 13.4, 13.5, 13.6
    
    Attributes:
        region_name: AWS region
        prefix: Path prefix for secrets
        role_arn: Optional IAM role ARN for cross-account access
        cache: Optional secret cache
    """
    
    def __init__(
        self,
        region_name: str = "us-east-1",
        prefix: str = "litellm/enterprise",
        role_arn: Optional[str] = None,
        cache_ttl_seconds: Optional[int] = 300,
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None
    ):
        """
        Initialize AWS Secrets Manager client.
        
        Args:
            region_name: AWS region name.
            prefix: Path prefix for all secrets.
            role_arn: Optional IAM role ARN for assume role.
            cache_ttl_seconds: Cache TTL (None to disable caching).
            aws_access_key_id: Optional AWS access key.
            aws_secret_access_key: Optional AWS secret key.
        """
        self.region_name = region_name
        self.prefix = prefix
        self.role_arn = role_arn
        self._aws_access_key_id = aws_access_key_id
        self._aws_secret_access_key = aws_secret_access_key
        
        # Initialize cache if TTL provided
        self._cache = SecretCache(cache_ttl_seconds) if cache_ttl_seconds else None
        
        # Lazy-load boto3 client
        self._client = None
    
    def _get_client(self):
        """Get or create boto3 Secrets Manager client."""
        if self._client is None:
            try:
                import boto3
                from botocore.config import Config
                
                config = Config(
                    region_name=self.region_name,
                    retries={"max_attempts": 3, "mode": "adaptive"}
                )
                
                session_kwargs = {}
                if self._aws_access_key_id and self._aws_secret_access_key:
                    session_kwargs["aws_access_key_id"] = self._aws_access_key_id
                    session_kwargs["aws_secret_access_key"] = self._aws_secret_access_key
                
                session = boto3.Session(**session_kwargs)
                
                if self.role_arn:
                    # Assume role for cross-account access
                    sts = session.client("sts", config=config)
                    assumed = sts.assume_role(
                        RoleArn=self.role_arn,
                        RoleSessionName="litellm-enterprise"
                    )
                    credentials = assumed["Credentials"]
                    self._client = boto3.client(
                        "secretsmanager",
                        region_name=self.region_name,
                        aws_access_key_id=credentials["AccessKeyId"],
                        aws_secret_access_key=credentials["SecretAccessKey"],
                        aws_session_token=credentials["SessionToken"],
                        config=config
                    )
                else:
                    self._client = session.client(
                        "secretsmanager",
                        config=config
                    )
                    
            except ImportError:
                raise ImportError(
                    "boto3 is required for AWS Secrets Manager. "
                    "Install with: pip install boto3"
                )
        
        return self._client
    
    def _get_secret_path(self, organization_id: str, secret_name: str) -> str:
        """
        Generate tenant-isolated secret path.
        
        Requirements: 13.2
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            Full AWS secret name/path.
        """
        return f"{self.prefix}/{organization_id}/{secret_name}"
    
    def _get_cache_key(self, organization_id: str, secret_name: str) -> str:
        """Generate cache key for a secret."""
        return f"aws:{organization_id}:{secret_name}"
    
    async def read_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> Optional[str]:
        """
        Read secret from AWS Secrets Manager.
        
        Requirements: 13.1
        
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
        
        secret_path = self._get_secret_path(organization_id, secret_name)
        
        try:
            client = self._get_client()
            response = client.get_secret_value(SecretId=secret_path)
            
            # Get the secret value
            if "SecretString" in response:
                value = response["SecretString"]
            else:
                # Binary secret - decode
                import base64
                value = base64.b64decode(response["SecretBinary"]).decode("utf-8")
            
            # Cache the value
            if self._cache:
                cache_key = self._get_cache_key(organization_id, secret_name)
                self._cache.set(cache_key, value)
            
            return value
            
        except Exception as e:
            error_code = getattr(e, "response", {}).get("Error", {}).get("Code", "")
            if error_code == "ResourceNotFoundException":
                logger.debug(f"Secret not found: {secret_path}")
                return None
            logger.exception(f"Failed to read secret {secret_path}: {e}")
            raise
    
    async def write_secret(
        self,
        organization_id: str,
        secret_name: str,
        secret_value: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> SecretWriteResult:
        """
        Write secret to AWS Secrets Manager.
        
        Requirements: 13.1, 13.3
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
            secret_value: The secret value.
            metadata: Optional metadata.
        
        Returns:
            SecretWriteResult with version info.
        """
        secret_path = self._get_secret_path(organization_id, secret_name)
        client = self._get_client()
        
        # Build tags from metadata
        tags = [
            {"Key": "organization_id", "Value": organization_id},
            {"Key": "managed_by", "Value": "litellm-enterprise"}
        ]
        
        if metadata:
            if "secret_type" in metadata:
                tags.append({"Key": "secret_type", "Value": str(metadata["secret_type"])})
            if "provider" in metadata:
                tags.append({"Key": "provider", "Value": metadata["provider"]})
            if "tags" in metadata and isinstance(metadata["tags"], dict):
                for k, v in metadata["tags"].items():
                    tags.append({"Key": k, "Value": str(v)})
        
        # Check if secret exists
        existing = await self.read_secret(organization_id, secret_name)
        
        try:
            if existing is not None:
                # Update existing secret
                response = client.put_secret_value(
                    SecretId=secret_path,
                    SecretString=secret_value
                )
                created = False
            else:
                # Create new secret
                description = metadata.get("description", "") if metadata else ""
                response = client.create_secret(
                    Name=secret_path,
                    SecretString=secret_value,
                    Description=description,
                    Tags=tags
                )
                created = True
            
            # Invalidate cache
            if self._cache:
                cache_key = self._get_cache_key(organization_id, secret_name)
                self._cache.invalidate(cache_key)
            
            return SecretWriteResult(
                name=secret_name,
                version=response.get("VersionId", "AWSCURRENT"),
                created=created,
                arn=response.get("ARN")
            )
            
        except Exception as e:
            logger.exception(f"Failed to write secret {secret_path}: {e}")
            raise
    
    async def delete_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> bool:
        """
        Delete secret from AWS Secrets Manager.
        
        Requirements: 13.1
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
        
        Returns:
            True if deleted, False if not found.
        """
        secret_path = self._get_secret_path(organization_id, secret_name)
        
        try:
            client = self._get_client()
            client.delete_secret(
                SecretId=secret_path,
                ForceDeleteWithoutRecovery=False  # Allow recovery
            )
            
            # Invalidate cache
            if self._cache:
                cache_key = self._get_cache_key(organization_id, secret_name)
                self._cache.invalidate(cache_key)
            
            return True
            
        except Exception as e:
            error_code = getattr(e, "response", {}).get("Error", {}).get("Code", "")
            if error_code == "ResourceNotFoundException":
                return False
            logger.exception(f"Failed to delete secret {secret_path}: {e}")
            raise
    
    async def list_secrets(
        self,
        organization_id: str
    ) -> List[SecretMetadata]:
        """
        List secrets for an organization (metadata only).
        
        Requirements: 13.4
        
        Args:
            organization_id: The organization ID.
        
        Returns:
            List of SecretMetadata.
        """
        prefix = f"{self.prefix}/{organization_id}/"
        secrets: List[SecretMetadata] = []
        
        try:
            client = self._get_client()
            paginator = client.get_paginator("list_secrets")
            
            for page in paginator.paginate(
                Filters=[{"Key": "name", "Values": [prefix]}]
            ):
                for secret in page.get("SecretList", []):
                    # Extract name from full path
                    full_name = secret["Name"]
                    name = full_name.replace(prefix, "")
                    
                    # Parse tags
                    tags = {}
                    secret_type = SecretType.OTHER
                    provider = None
                    
                    for tag in secret.get("Tags", []):
                        if tag["Key"] == "secret_type":
                            try:
                                secret_type = SecretType(tag["Value"])
                            except ValueError:
                                pass
                        elif tag["Key"] == "provider":
                            provider = tag["Value"]
                        elif tag["Key"] not in ("organization_id", "managed_by"):
                            tags[tag["Key"]] = tag["Value"]
                    
                    secrets.append(SecretMetadata(
                        name=name,
                        secret_type=secret_type,
                        provider=provider,
                        description=secret.get("Description"),
                        created_at=secret.get("CreatedDate"),
                        updated_at=secret.get("LastChangedDate"),
                        last_rotated_at=secret.get("LastRotatedDate"),
                        tags=tags
                    ))
            
            return secrets
            
        except Exception as e:
            logger.exception(f"Failed to list secrets for org {organization_id}: {e}")
            raise
    
    async def rotate_secret(
        self,
        organization_id: str,
        secret_name: str,
        new_value: str
    ) -> SecretWriteResult:
        """
        Rotate secret with version tracking.
        
        Requirements: 13.5
        
        AWS Secrets Manager handles versioning automatically.
        
        Args:
            organization_id: The organization ID.
            secret_name: Name of the secret.
            new_value: The new secret value.
        
        Returns:
            SecretWriteResult with new version info.
        """
        secret_path = self._get_secret_path(organization_id, secret_name)
        
        try:
            client = self._get_client()
            
            # Put new secret value - AWS handles versioning
            response = client.put_secret_value(
                SecretId=secret_path,
                SecretString=new_value
            )
            
            # Update rotation timestamp via tags
            try:
                client.tag_resource(
                    SecretId=secret_path,
                    Tags=[{
                        "Key": "last_rotated_at",
                        "Value": datetime.utcnow().isoformat()
                    }]
                )
            except Exception:
                pass  # Non-critical
            
            # Invalidate cache
            if self._cache:
                cache_key = self._get_cache_key(organization_id, secret_name)
                self._cache.invalidate(cache_key)
            
            return SecretWriteResult(
                name=secret_name,
                version=response.get("VersionId", "AWSCURRENT"),
                created=False,
                arn=response.get("ARN")
            )
            
        except Exception as e:
            logger.exception(f"Failed to rotate secret {secret_path}: {e}")
            raise
