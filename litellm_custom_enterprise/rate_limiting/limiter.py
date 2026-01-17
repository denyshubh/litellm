"""
Rate Limiter

Implements distributed rate limiting using Redis sliding window algorithm.

Requirements: 11.1, 11.2, 11.4, 11.5, 11.6
"""

import logging
import time
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

# Configure logging
logger = logging.getLogger(__name__)


class RateLimitConfig(BaseModel):
    """Rate limit configuration."""
    rpm_limit: Optional[int] = Field(None, description="Requests per minute limit")
    tpm_limit: Optional[int] = Field(None, description="Tokens per minute limit")
    window_seconds: int = Field(default=60, description="Sliding window size in seconds")


class RateLimitResult(BaseModel):
    """Result of rate limit check."""
    allowed: bool = Field(..., description="Whether the request is allowed")
    limit: int = Field(..., description="The rate limit")
    remaining: int = Field(..., description="Remaining requests/tokens")
    reset_at: int = Field(..., description="Unix timestamp when limit resets")
    retry_after: Optional[int] = Field(None, description="Seconds until retry allowed")


class RateLimitExceededError(Exception):
    """Raised when rate limit is exceeded."""
    
    def __init__(
        self,
        message: str,
        entity_type: str,
        entity_id: str,
        limit_type: str,
        result: RateLimitResult
    ):
        self.message = message
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.limit_type = limit_type
        self.result = result
        super().__init__(message)


class RateLimiter:
    """
    Distributed rate limiter using Redis sliding window.
    
    This class implements:
    - Sliding window rate limiting algorithm
    - RPM (requests per minute) limit checking
    - TPM (tokens per minute) limit checking
    - Rate limit header generation
    
    Requirements: 11.1, 11.2, 11.4, 11.5, 11.6
    
    Attributes:
        redis: Redis client for distributed state
        prisma_client: Optional Prisma client for config lookups
    """
    
    def __init__(
        self,
        redis_client: Any,
        prisma_client: Optional[Any] = None,
        default_window_seconds: int = 60
    ):
        """
        Initialize the RateLimiter.
        
        Args:
            redis_client: Redis client (async).
            prisma_client: Optional Prisma client for config lookups.
            default_window_seconds: Default sliding window size.
        """
        self.redis = redis_client
        self.prisma_client = prisma_client
        self.default_window_seconds = default_window_seconds
        
        # Cache for rate limit configs
        self._config_cache: Dict[str, tuple] = {}
        self._cache_ttl: int = 60  # 1 minute
    
    async def check_rate_limit(
        self,
        entity_type: str,
        entity_id: str,
        limit_type: str,
        increment: int = 1
    ) -> RateLimitResult:
        """
        Check and increment rate limit counter.
        
        Requirements: 11.1, 11.2, 11.4
        
        Args:
            entity_type: Type of entity (organization, team, user, key).
            entity_id: The entity identifier.
            limit_type: Type of limit (rpm, tpm).
            increment: Amount to increment (1 for RPM, token count for TPM).
        
        Returns:
            RateLimitResult with allowed status and limit info.
        """
        # Get limit configuration
        config = await self._get_limit_config(entity_type, entity_id)
        
        # Get the appropriate limit
        if limit_type == "rpm":
            limit = config.rpm_limit
        elif limit_type == "tpm":
            limit = config.tpm_limit
        else:
            limit = None
        
        # If no limit configured, allow
        if limit is None:
            return RateLimitResult(
                allowed=True,
                limit=0,
                remaining=0,
                reset_at=0
            )
        
        # Build Redis key
        key = f"ratelimit:{entity_type}:{entity_id}:{limit_type}"
        window_seconds = config.window_seconds
        
        now = time.time()
        window_start = now - window_seconds
        
        try:
            # Use Redis pipeline for atomic operations
            pipe = self.redis.pipeline()
            
            # Remove old entries outside the window
            pipe.zremrangebyscore(key, 0, window_start)
            
            # Add current request with timestamp as score
            # For TPM, we store the increment value in the member
            member = f"{now}:{increment}"
            pipe.zadd(key, {member: now})
            
            # Get count of entries in window
            pipe.zcard(key)
            
            # Set expiry on the key
            pipe.expire(key, window_seconds * 2)
            
            results = await pipe.execute()
            entry_count = results[2]
            
            # For TPM, we need to sum the values, not just count
            if limit_type == "tpm":
                current_usage = await self._sum_window_values(key, window_start)
            else:
                current_usage = entry_count
            
            # Check if limit exceeded
            allowed = current_usage <= limit
            remaining = max(0, limit - current_usage)
            reset_at = int(now + window_seconds)
            
            return RateLimitResult(
                allowed=allowed,
                limit=limit,
                remaining=remaining,
                reset_at=reset_at,
                retry_after=window_seconds if not allowed else None
            )
            
        except Exception as e:
            logger.exception(f"Rate limit check failed: {e}")
            # On error, allow the request (fail open)
            return RateLimitResult(
                allowed=True,
                limit=limit,
                remaining=limit,
                reset_at=int(now + window_seconds)
            )
    
    async def check_and_enforce(
        self,
        entity_type: str,
        entity_id: str,
        limit_type: str,
        increment: int = 1
    ) -> RateLimitResult:
        """
        Check rate limit and raise if exceeded.
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
            limit_type: Type of limit (rpm, tpm).
            increment: Amount to increment.
        
        Returns:
            RateLimitResult if allowed.
        
        Raises:
            RateLimitExceededError: If rate limit is exceeded.
        """
        result = await self.check_rate_limit(entity_type, entity_id, limit_type, increment)
        
        if not result.allowed:
            raise RateLimitExceededError(
                message=f"Rate limit exceeded for {entity_type} {entity_id}",
                entity_type=entity_type,
                entity_id=entity_id,
                limit_type=limit_type,
                result=result
            )
        
        return result
    
    async def get_current_usage(
        self,
        entity_type: str,
        entity_id: str,
        limit_type: str
    ) -> int:
        """
        Get current usage without incrementing.
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
            limit_type: Type of limit (rpm, tpm).
        
        Returns:
            Current usage count.
        """
        key = f"ratelimit:{entity_type}:{entity_id}:{limit_type}"
        config = await self._get_limit_config(entity_type, entity_id)
        
        now = time.time()
        window_start = now - config.window_seconds
        
        try:
            if limit_type == "tpm":
                return await self._sum_window_values(key, window_start)
            else:
                # Clean old entries first
                await self.redis.zremrangebyscore(key, 0, window_start)
                return await self.redis.zcard(key)
        except Exception as e:
            logger.warning(f"Failed to get current usage: {e}")
            return 0
    
    async def _sum_window_values(self, key: str, window_start: float) -> int:
        """
        Sum values in sliding window (for TPM).
        
        Args:
            key: Redis key.
            window_start: Start of the window (timestamp).
        
        Returns:
            Sum of values in the window.
        """
        try:
            # Get all entries in the window
            entries = await self.redis.zrangebyscore(key, window_start, "+inf")
            
            total = 0
            for entry in entries:
                # Entry format: "timestamp:value"
                if isinstance(entry, bytes):
                    entry = entry.decode()
                parts = entry.split(":")
                if len(parts) >= 2:
                    try:
                        total += int(parts[1])
                    except ValueError:
                        total += 1
                else:
                    total += 1
            
            return total
            
        except Exception as e:
            logger.warning(f"Failed to sum window values: {e}")
            return 0
    
    async def _get_limit_config(
        self,
        entity_type: str,
        entity_id: str
    ) -> RateLimitConfig:
        """
        Get rate limit configuration for entity.
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
        
        Returns:
            RateLimitConfig for the entity.
        """
        cache_key = f"{entity_type}:{entity_id}"
        
        # Check cache
        if cache_key in self._config_cache:
            config, cached_at = self._config_cache[cache_key]
            if time.time() - cached_at < self._cache_ttl:
                return config
        
        # Default config
        config = RateLimitConfig(window_seconds=self.default_window_seconds)
        
        if self.prisma_client:
            try:
                # Try to get from rate limit config table
                db_config = await self.prisma_client.db.litellm_ratelimitconfig.find_first(
                    where={
                        "entity_type": entity_type,
                        "entity_id": entity_id
                    }
                )
                
                if db_config:
                    config = RateLimitConfig(
                        rpm_limit=db_config.rpm_limit,
                        tpm_limit=db_config.tpm_limit,
                        window_seconds=db_config.window_seconds or self.default_window_seconds
                    )
                else:
                    # Fall back to entity-specific limits
                    config = await self._get_entity_limits(entity_type, entity_id)
                    
            except Exception as e:
                logger.warning(f"Failed to get rate limit config: {e}")
        
        # Cache the config
        self._config_cache[cache_key] = (config, time.time())
        
        return config
    
    async def _get_entity_limits(
        self,
        entity_type: str,
        entity_id: str
    ) -> RateLimitConfig:
        """Get limits from entity's budget table."""
        try:
            budget_id = None
            
            if entity_type == "organization":
                org = await self.prisma_client.db.litellm_organizationtable.find_unique(
                    where={"organization_id": entity_id}
                )
                budget_id = org.budget_id if org else None
                
            elif entity_type == "team":
                team = await self.prisma_client.db.litellm_teamtable.find_unique(
                    where={"team_id": entity_id}
                )
                budget_id = team.budget_id if team else None
                
            elif entity_type == "key":
                key = await self.prisma_client.db.litellm_verificationtoken.find_first(
                    where={"token": entity_id}
                )
                budget_id = key.budget_id if key else None
            
            if budget_id:
                budget = await self.prisma_client.db.litellm_budgettable.find_unique(
                    where={"budget_id": budget_id}
                )
                if budget:
                    return RateLimitConfig(
                        rpm_limit=budget.rpm_limit,
                        tpm_limit=budget.tpm_limit,
                        window_seconds=self.default_window_seconds
                    )
            
            return RateLimitConfig(window_seconds=self.default_window_seconds)
            
        except Exception as e:
            logger.warning(f"Failed to get entity limits: {e}")
            return RateLimitConfig(window_seconds=self.default_window_seconds)
    
    def get_rate_limit_headers(
        self,
        result: RateLimitResult,
        limit_type: str
    ) -> Dict[str, str]:
        """
        Generate rate limit headers for response.
        
        Requirements: 11.5
        
        Args:
            result: The rate limit check result.
            limit_type: Type of limit (rpm, tpm).
        
        Returns:
            Dict of header name to value.
        """
        prefix = f"X-RateLimit-{limit_type.upper()}"
        headers = {
            f"{prefix}-Limit": str(result.limit),
            f"{prefix}-Remaining": str(result.remaining),
            f"{prefix}-Reset": str(result.reset_at)
        }
        
        if result.retry_after:
            headers["Retry-After"] = str(result.retry_after)
        
        return headers
    
    async def set_rate_limit(
        self,
        entity_type: str,
        entity_id: str,
        rpm_limit: Optional[int] = None,
        tpm_limit: Optional[int] = None,
        window_seconds: Optional[int] = None
    ) -> None:
        """
        Set rate limit configuration for an entity.
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
            rpm_limit: Requests per minute limit.
            tpm_limit: Tokens per minute limit.
            window_seconds: Sliding window size.
        """
        if not self.prisma_client:
            raise ValueError("Prisma client required for setting rate limits")
        
        try:
            # Check if config exists
            existing = await self.prisma_client.db.litellm_ratelimitconfig.find_first(
                where={
                    "entity_type": entity_type,
                    "entity_id": entity_id
                }
            )
            
            data = {}
            if rpm_limit is not None:
                data["rpm_limit"] = rpm_limit
            if tpm_limit is not None:
                data["tpm_limit"] = tpm_limit
            if window_seconds is not None:
                data["window_seconds"] = window_seconds
            
            if existing:
                await self.prisma_client.db.litellm_ratelimitconfig.update(
                    where={"id": existing.id},
                    data=data
                )
            else:
                await self.prisma_client.db.litellm_ratelimitconfig.create(
                    data={
                        "entity_type": entity_type,
                        "entity_id": entity_id,
                        **data
                    }
                )
            
            # Invalidate cache
            cache_key = f"{entity_type}:{entity_id}"
            self._config_cache.pop(cache_key, None)
            
        except Exception as e:
            logger.exception(f"Failed to set rate limit: {e}")
            raise
    
    def invalidate_cache(
        self,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None
    ) -> None:
        """Invalidate rate limit config cache."""
        if entity_type and entity_id:
            cache_key = f"{entity_type}:{entity_id}"
            self._config_cache.pop(cache_key, None)
        else:
            self._config_cache.clear()
