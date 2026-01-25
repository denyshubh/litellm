"""
Custom Enterprise Hooks

Implements the hook system for custom enterprise features by extending CustomLogger.
This provides proper integration with LiteLLM's callback system and lifecycle hooks.

The hook system replaces middleware for LLM-level concerns:
- Request interception and transformation
- Response processing and tracking
- Tenant-specific routing
- Deployment-specific modifications

Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6
"""

import logging
from typing import Any, Dict, List, Optional, Union

from litellm._logging import verbose_logger
from litellm.integrations.custom_logger import CustomLogger
from litellm.types.utils import (
    CallTypes,
    CallTypesLiteral,
    LLMResponseTypes,
)

# Configure logging
logger = logging.getLogger(__name__)


class CustomEnterpriseHooks(CustomLogger):
    """
    Enterprise hook system extending CustomLogger.
    
    This class provides hooks that run at the correct lifecycle stages:
    - async_pre_call_hook: Before LLM call (after routing)
    - async_post_call_success_hook: After successful LLM call
    - async_filter_deployments: Filter deployments for routing
    - async_pre_call_deployment_hook: Modify request before deployment
    
    The hooks have access to model, deployment, and routing information,
    unlike middleware which runs at the HTTP level.
    
    Requirements: 2.1, 2.2
    
    Attributes:
        internal_usage_cache: LiteLLM's internal cache for storing data
        prisma_client: Database client for queries
        redis_client: Optional Redis client for caching
        tenant_manager: Manager for tenant operations
        rate_limiter: Rate limiter for RPM/TPM checks
        cost_tracker: Cost tracker for billing
        audit_logger: Audit logger for security events
    """
    
    def __init__(
        self,
        internal_usage_cache: Any,
        prisma_client: Any,
        redis_client: Optional[Any] = None,
        **kwargs
    ):
        """
        Initialize the CustomEnterpriseHooks.
        
        Requirements: 2.1, 2.2
        
        Args:
            internal_usage_cache: LiteLLM's InternalUsageCache instance
            prisma_client: Prisma client for database operations
            redis_client: Optional Redis client for caching
            **kwargs: Additional arguments passed to CustomLogger
        """
        super().__init__(**kwargs)
        
        self.internal_usage_cache = internal_usage_cache
        self.prisma_client = prisma_client
        self.redis_client = redis_client
        
        # Initialize sub-components
        self.tenant_manager = None
        self.rate_limiter = None
        self.cost_tracker = None
        self.audit_logger = None
        
        # Lazy-load components to avoid circular imports
        self._initialize_components()
        
        verbose_logger.info("CustomEnterpriseHooks initialized")
    
    def _initialize_components(self) -> None:
        """
        Initialize sub-components for tenant management, rate limiting, etc.
        
        This is done lazily to avoid circular imports and allow
        components to be optional.
        """
        try:
            from litellm_custom_enterprise.multi_tenant.tenant_manager import TenantManager
            self.tenant_manager = TenantManager(self.prisma_client)
        except Exception as e:
            verbose_logger.warning(f"Failed to initialize TenantManager: {e}")
        
        try:
            from litellm_custom_enterprise.rate_limiting.limiter import RateLimiter
            if self.redis_client:
                self.rate_limiter = RateLimiter(
                    redis_client=self.redis_client,
                    prisma_client=self.prisma_client
                )
        except Exception as e:
            verbose_logger.warning(f"Failed to initialize RateLimiter: {e}")
        
        try:
            from litellm_custom_enterprise.billing.cost_tracker import CostTracker
            self.cost_tracker = CostTracker(
                prisma_client=self.prisma_client,
                audit_logger=self.audit_logger
            )
        except Exception as e:
            verbose_logger.warning(f"Failed to initialize CostTracker: {e}")
        
        try:
            from litellm_custom_enterprise.audit.logger import AuditLogger
            self.audit_logger = AuditLogger(self.prisma_client)
        except Exception as e:
            verbose_logger.warning(f"Failed to initialize AuditLogger: {e}")
    
    async def async_pre_call_hook(
        self,
        user_api_key_dict: "UserAPIKeyAuth",  # type: ignore
        cache: "DualCache",  # type: ignore
        data: Dict,
        call_type: CallTypesLiteral,
    ) -> Optional[Union[Exception, str, Dict]]:
        """
        Pre-call hook runs before LLM call, after routing.
        
        This hook:
        1. Extracts tenant context from user_api_key_dict
        2. Stores tenant_id and organization_id in litellm_metadata
        3. Checks rate limits (RPM) before call
        4. Transforms request data as needed
        
        Requirements: 2.3
        
        Args:
            user_api_key_dict: User authentication and authorization info
            cache: LiteLLM's dual cache (Redis + in-memory)
            data: Request data dictionary
            call_type: Type of call (completion, embedding, etc.)
        
        Returns:
            - Modified data dict to continue with modified request
            - Exception to abort the call
            - None to continue with original request
        """
        try:
            # Extract tenant context from user_api_key_dict
            tenant_id, organization_id = await self._extract_tenant_context(
                user_api_key_dict
            )
            
            # Store in litellm_metadata for downstream use
            if "litellm_metadata" not in data:
                data["litellm_metadata"] = {}
            
            if tenant_id:
                data["litellm_metadata"]["tenant_id"] = tenant_id
            if organization_id:
                data["litellm_metadata"]["organization_id"] = organization_id
            
            # Store user_id for tracking
            user_id = getattr(user_api_key_dict, "user_id", None)
            if user_id:
                data["litellm_metadata"]["user_id"] = user_id
            
            # Store team_id if available
            team_id = getattr(user_api_key_dict, "team_id", None)
            if team_id:
                data["litellm_metadata"]["team_id"] = team_id
            
            verbose_logger.debug(
                f"Tenant context extracted: org={organization_id}, "
                f"tenant={tenant_id}, user={user_id}, team={team_id}"
            )
            
            # Check rate limits (RPM) before call
            if self.rate_limiter and organization_id:
                await self._check_rate_limits(
                    organization_id=organization_id,
                    team_id=team_id,
                    user_id=user_id,
                    check_rpm=True,
                    check_tpm=False  # TPM tracked post-call
                )
            
            # Transform request data if needed
            # (e.g., add tenant-specific parameters, validate access)
            data = await self._transform_request(data, user_api_key_dict)
            
            return data
            
        except Exception as e:
            verbose_logger.error(f"Error in async_pre_call_hook: {e}")
            # Return exception to abort the call
            return e
    
    async def _extract_tenant_context(
        self,
        user_api_key_dict: "UserAPIKeyAuth"  # type: ignore
    ) -> tuple[Optional[str], Optional[str]]:
        """
        Extract tenant_id and organization_id from user authentication.
        
        This method extracts tenant context from the UserAPIKeyAuth object
        populated by LiteLLM's authentication middleware. It replaces the
        tenant context extraction previously done in TenantMiddleware.
        
        Requirements: 2.1, 11.3, 11.4
        
        Args:
            user_api_key_dict: User authentication object
        
        Returns:
            Tuple of (tenant_id, organization_id)
        """
        # Extract organization ID (LiteLLM uses org_id)
        organization_id = getattr(user_api_key_dict, "org_id", None)
        
        # For now, use organization_id as tenant_id
        # In a more complex setup, you might have separate tenant hierarchy
        tenant_id = organization_id
        
        verbose_logger.debug(
            f"Extracted tenant context: tenant_id={tenant_id}, "
            f"organization_id={organization_id}"
        )
        
        return tenant_id, organization_id
    
    async def _check_rate_limits(
        self,
        organization_id: str,
        team_id: Optional[str],
        user_id: Optional[str],
        check_rpm: bool = True,
        check_tpm: bool = False
    ) -> None:
        """
        Check rate limits at organization, team, and user levels.
        
        Args:
            organization_id: Organization ID
            team_id: Optional team ID
            user_id: Optional user ID
            check_rpm: Whether to check RPM limits
            check_tpm: Whether to check TPM limits
        
        Raises:
            Exception: If rate limit is exceeded
        """
        if not self.rate_limiter:
            return
        
        try:
            from litellm_custom_enterprise.rate_limiting.limiter import (
                RateLimitExceededError,
            )
            
            # Check organization limit
            if check_rpm:
                result = await self.rate_limiter.check_rate_limit(
                    entity_type="organization",
                    entity_id=organization_id,
                    limit_type="rpm",
                    increment=1
                )
                if not result.allowed:
                    raise RateLimitExceededError(
                        message="Organization rate limit exceeded",
                        entity_type="organization",
                        entity_id=organization_id,
                        limit_type="rpm",
                        result=result
                    )
            
            # Check team limit
            if team_id and check_rpm:
                result = await self.rate_limiter.check_rate_limit(
                    entity_type="team",
                    entity_id=team_id,
                    limit_type="rpm",
                    increment=1
                )
                if not result.allowed:
                    raise RateLimitExceededError(
                        message="Team rate limit exceeded",
                        entity_type="team",
                        entity_id=team_id,
                        limit_type="rpm",
                        result=result
                    )
            
            # Check user limit
            if user_id and check_rpm:
                result = await self.rate_limiter.check_rate_limit(
                    entity_type="user",
                    entity_id=user_id,
                    limit_type="rpm",
                    increment=1
                )
                if not result.allowed:
                    raise RateLimitExceededError(
                        message="User rate limit exceeded",
                        entity_type="user",
                        entity_id=user_id,
                        limit_type="rpm",
                        result=result
                    )
                    
        except Exception as e:
            verbose_logger.error(f"Rate limit check failed: {e}")
            raise
    
    async def _transform_request(
        self,
        data: Dict,
        user_api_key_dict: "UserAPIKeyAuth"  # type: ignore
    ) -> Dict:
        """
        Transform request data based on tenant context.
        
        This can be used to:
        - Add tenant-specific parameters
        - Validate access to resources
        - Modify prompts or parameters
        
        Args:
            data: Request data
            user_api_key_dict: User authentication
        
        Returns:
            Modified request data
        """
        # Placeholder for request transformation logic
        # Can be extended based on specific requirements
        return data
    
    # Placeholder methods for other hooks - will be implemented in subsequent subtasks
    async def async_post_call_success_hook(
        self,
        data: Dict,
        user_api_key_dict: "UserAPIKeyAuth",  # type: ignore
        response: LLMResponseTypes,
    ) -> Any:
        """
        Post-call hook runs after successful LLM call.
        
        This hook:
        1. Tracks costs and usage
        2. Updates TPM rate limits
        3. Logs audit events
        4. Transforms response if needed
        
        Requirements: 2.4
        
        Args:
            data: Request data dictionary
            user_api_key_dict: User authentication and authorization info
            response: Response from the LLM provider
        
        Returns:
            Modified response or original response
        """
        try:
            # Extract tenant context from data
            litellm_metadata = data.get("litellm_metadata", {})
            tenant_id = litellm_metadata.get("tenant_id")
            organization_id = litellm_metadata.get("organization_id")
            user_id = litellm_metadata.get("user_id")
            team_id = litellm_metadata.get("team_id")
            
            verbose_logger.debug(
                f"Post-call hook: org={organization_id}, tenant={tenant_id}, "
                f"user={user_id}, team={team_id}"
            )
            
            # Track costs and usage
            if self.cost_tracker:
                await self._track_cost(
                    data=data,
                    response=response,
                    organization_id=organization_id,
                    team_id=team_id,
                    user_id=user_id
                )
            
            # Update TPM rate limits
            if self.rate_limiter and organization_id:
                await self._update_tpm_limits(
                    response=response,
                    organization_id=organization_id,
                    team_id=team_id,
                    user_id=user_id
                )
            
            # Log audit event
            if self.audit_logger:
                await self._log_audit_event(
                    event_type="llm_call_success",
                    data=data,
                    response=response,
                    organization_id=organization_id,
                    team_id=team_id,
                    user_id=user_id
                )
            
            # Transform response if needed
            response = await self._transform_response(response, data)
            
            return response
            
        except Exception as e:
            verbose_logger.error(f"Error in async_post_call_success_hook: {e}")
            # Don't fail the request if post-processing fails
            return response
    
    async def _track_cost(
        self,
        data: Dict,
        response: LLMResponseTypes,
        organization_id: Optional[str],
        team_id: Optional[str],
        user_id: Optional[str]
    ) -> None:
        """
        Track costs and usage for billing.
        
        Args:
            data: Request data
            response: Response from LLM
            organization_id: Organization ID
            team_id: Team ID
            user_id: User ID
        """
        if not self.cost_tracker:
            return
        
        try:
            # Extract cost from response
            cost = self._calculate_cost(data, response)
            
            # Extract token counts
            tokens = self._extract_tokens(response)
            
            # Get model
            model = data.get("model", "unknown")
            
            # Record cost
            await self.cost_tracker._record_cost(
                organization_id=organization_id,
                team_id=team_id,
                user_id=user_id,
                api_key=None,  # Can be extracted if needed
                cost=cost,
                model=model,
                tokens=tokens,
                timestamp=data.get("end_time") or data.get("start_time")
            )
            
            verbose_logger.debug(
                f"Tracked cost ${cost:.6f} for org={organization_id}, "
                f"model={model}, tokens={tokens['total_tokens']}"
            )
            
        except Exception as e:
            verbose_logger.warning(f"Failed to track cost: {e}")
    
    def _calculate_cost(
        self,
        data: Dict,
        response: LLMResponseTypes
    ) -> float:
        """
        Calculate cost based on token usage and model pricing.
        
        Args:
            data: Request data
            response: Response from LLM
        
        Returns:
            Cost in USD
        """
        # Try to get cost from response
        if hasattr(response, "_hidden_params"):
            hidden = response._hidden_params
            if isinstance(hidden, dict) and "response_cost" in hidden:
                return float(hidden["response_cost"])
        
        # Try to calculate using LiteLLM's cost calculation
        try:
            import litellm
            
            usage = getattr(response, "usage", None)
            if usage:
                model = data.get("model", "")
                prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
                completion_tokens = getattr(usage, "completion_tokens", 0) or 0
                
                cost = litellm.completion_cost(
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens
                )
                return float(cost) if cost else 0.0
        except Exception:
            pass
        
        return 0.0
    
    def _extract_tokens(self, response: LLMResponseTypes) -> Dict[str, int]:
        """
        Extract token counts from response.
        
        Args:
            response: Response from LLM
        
        Returns:
            Dict with prompt_tokens, completion_tokens, total_tokens
        """
        tokens = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0
        }
        
        usage = getattr(response, "usage", None)
        if usage:
            tokens["prompt_tokens"] = getattr(usage, "prompt_tokens", 0) or 0
            tokens["completion_tokens"] = getattr(usage, "completion_tokens", 0) or 0
            tokens["total_tokens"] = getattr(usage, "total_tokens", 0) or 0
        
        return tokens
    
    async def _update_tpm_limits(
        self,
        response: LLMResponseTypes,
        organization_id: str,
        team_id: Optional[str],
        user_id: Optional[str]
    ) -> None:
        """
        Update TPM (tokens per minute) rate limits.
        
        Args:
            response: Response from LLM
            organization_id: Organization ID
            team_id: Team ID
            user_id: User ID
        """
        if not self.rate_limiter:
            return
        
        try:
            tokens = self._extract_tokens(response)
            total_tokens = tokens["total_tokens"]
            
            if total_tokens <= 0:
                return
            
            # Update TPM at each level
            await self.rate_limiter.check_rate_limit(
                entity_type="organization",
                entity_id=organization_id,
                limit_type="tpm",
                increment=total_tokens
            )
            
            if team_id:
                await self.rate_limiter.check_rate_limit(
                    entity_type="team",
                    entity_id=team_id,
                    limit_type="tpm",
                    increment=total_tokens
                )
            
            if user_id:
                await self.rate_limiter.check_rate_limit(
                    entity_type="user",
                    entity_id=user_id,
                    limit_type="tpm",
                    increment=total_tokens
                )
            
            verbose_logger.debug(
                f"Updated TPM limits: {total_tokens} tokens for org={organization_id}"
            )
            
        except Exception as e:
            verbose_logger.warning(f"Failed to update TPM limits: {e}")
    
    async def _log_audit_event(
        self,
        event_type: str,
        data: Dict,
        response: LLMResponseTypes,
        organization_id: Optional[str],
        team_id: Optional[str],
        user_id: Optional[str]
    ) -> None:
        """
        Log audit event for the LLM call.
        
        Args:
            event_type: Type of event
            data: Request data
            response: Response from LLM
            organization_id: Organization ID
            team_id: Team ID
            user_id: User ID
        """
        if not self.audit_logger:
            return
        
        try:
            await self.audit_logger.log_event(
                event_type=event_type,
                tenant_id=organization_id,
                organization_id=organization_id,
                user_id=user_id,
                metadata={
                    "model": data.get("model"),
                    "call_type": data.get("call_type"),
                    "response_id": getattr(response, "id", None),
                    "team_id": team_id
                }
            )
            
            verbose_logger.debug(
                f"Logged audit event: {event_type} for org={organization_id}"
            )
            
        except Exception as e:
            verbose_logger.warning(f"Failed to log audit event: {e}")
    
    async def _transform_response(
        self,
        response: LLMResponseTypes,
        data: Dict
    ) -> LLMResponseTypes:
        """
        Transform response if needed.
        
        This can be used to:
        - Add tenant-specific metadata
        - Filter or modify response content
        - Add custom headers
        
        Args:
            response: Response from LLM
            data: Request data
        
        Returns:
            Modified or original response
        """
        # Placeholder for response transformation logic
        # Can be extended based on specific requirements
        return response
    
    async def async_filter_deployments(
        self,
        model: str,
        healthy_deployments: List,
        messages: Optional[List],
        request_kwargs: Optional[Dict] = None,
        parent_otel_span: Optional[Any] = None,
    ) -> List[Dict]:
        """
        Filter deployments based on tenant/organization access.
        
        This hook allows tenant-specific model routing and organization-level
        deployment restrictions. It runs during the routing decision process
        to filter which deployments are available for a given tenant.
        
        Requirements: 2.5
        
        Args:
            model: Model name being requested
            healthy_deployments: List of healthy deployments available
            messages: Optional messages from the request
            request_kwargs: Optional request kwargs containing metadata
            parent_otel_span: Optional OpenTelemetry span for tracing
        
        Returns:
            Filtered list of deployments accessible by the tenant
        """
        try:
            if request_kwargs is None or not healthy_deployments:
                return healthy_deployments
            
            # Extract tenant context from request kwargs
            litellm_metadata = request_kwargs.get("litellm_metadata", {})
            tenant_id = litellm_metadata.get("tenant_id")
            organization_id = litellm_metadata.get("organization_id")
            
            if not tenant_id and not organization_id:
                # No tenant context - return all deployments
                return healthy_deployments
            
            verbose_logger.debug(
                f"Filtering deployments for org={organization_id}, "
                f"tenant={tenant_id}, model={model}"
            )
            
            # Get allowed deployments for this tenant
            if self.tenant_manager:
                allowed_deployments = await self._get_allowed_deployments(
                    tenant_id=tenant_id,
                    organization_id=organization_id,
                    model=model
                )
                
                if allowed_deployments is not None:
                    # Filter deployments based on tenant access
                    filtered = [
                        deployment for deployment in healthy_deployments
                        if self._is_deployment_allowed(deployment, allowed_deployments)
                    ]
                    
                    verbose_logger.debug(
                        f"Filtered {len(healthy_deployments)} deployments to "
                        f"{len(filtered)} for org={organization_id}"
                    )
                    
                    return filtered if filtered else healthy_deployments
            
            # If no filtering rules, return all deployments
            return healthy_deployments
            
        except Exception as e:
            verbose_logger.error(f"Error in async_filter_deployments: {e}")
            # On error, return all deployments (fail open)
            return healthy_deployments
    
    async def _get_allowed_deployments(
        self,
        tenant_id: Optional[str],
        organization_id: Optional[str],
        model: str
    ) -> Optional[List[str]]:
        """
        Get list of allowed deployment IDs for a tenant.
        
        Args:
            tenant_id: Tenant ID
            organization_id: Organization ID
            model: Model name
        
        Returns:
            List of allowed deployment IDs, or None if no restrictions
        """
        if not self.tenant_manager:
            return None
        
        try:
            # This would query the database for tenant-specific deployment access
            # For now, return None to indicate no restrictions
            # In a real implementation, you would:
            # 1. Query tenant/org configuration for allowed deployments
            # 2. Check if specific models are restricted
            # 3. Return list of allowed deployment IDs
            
            allowed = await self.tenant_manager.get_allowed_deployments(
                tenant_id=tenant_id,
                organization_id=organization_id,
                model=model
            )
            
            return allowed
            
        except Exception as e:
            verbose_logger.warning(f"Failed to get allowed deployments: {e}")
            return None
    
    def _is_deployment_allowed(
        self,
        deployment: Dict,
        allowed_deployments: List[str]
    ) -> bool:
        """
        Check if a deployment is in the allowed list.
        
        Args:
            deployment: Deployment dictionary
            allowed_deployments: List of allowed deployment IDs
        
        Returns:
            True if deployment is allowed, False otherwise
        """
        # Extract deployment ID from various possible locations
        deployment_id = (
            deployment.get("model_info", {}).get("id") or
            deployment.get("litellm_params", {}).get("model") or
            deployment.get("model_name")
        )
        
        if not deployment_id:
            # If we can't identify the deployment, allow it
            return True
        
        return deployment_id in allowed_deployments
    
    async def async_pre_call_deployment_hook(
        self,
        kwargs: Dict[str, Any],
        call_type: Optional[CallTypes]
    ) -> Optional[Dict]:
        """
        Modify request just before sending to specific deployment.
        
        This hook runs after a deployment is selected but before the request
        is sent. It allows deployment-specific transformations such as:
        - Adding tenant-specific headers
        - Applying deployment-specific parameters
        - Modifying the request based on tenant configuration
        
        Requirements: 2.6
        
        Args:
            kwargs: Request kwargs to be sent to the deployment
            call_type: Type of call (completion, embedding, etc.)
        
        Returns:
            Modified kwargs or None to use original kwargs
        """
        try:
            # Extract tenant context from kwargs
            litellm_metadata = kwargs.get("litellm_metadata", {})
            tenant_id = litellm_metadata.get("tenant_id")
            organization_id = litellm_metadata.get("organization_id")
            
            if not tenant_id and not organization_id:
                # No tenant context - return original kwargs
                return kwargs
            
            verbose_logger.debug(
                f"Pre-deployment hook: org={organization_id}, tenant={tenant_id}"
            )
            
            # Add tenant-specific headers
            if tenant_id:
                if "extra_headers" not in kwargs:
                    kwargs["extra_headers"] = {}
                
                # Add tenant ID header for downstream services
                kwargs["extra_headers"]["X-Tenant-ID"] = tenant_id
                
                if organization_id:
                    kwargs["extra_headers"]["X-Organization-ID"] = organization_id
                
                verbose_logger.debug(
                    f"Added tenant headers: tenant={tenant_id}, org={organization_id}"
                )
            
            # Apply deployment-specific transformations
            kwargs = await self._apply_deployment_transformations(
                kwargs=kwargs,
                tenant_id=tenant_id,
                organization_id=organization_id,
                call_type=call_type
            )
            
            return kwargs
            
        except Exception as e:
            verbose_logger.error(f"Error in async_pre_call_deployment_hook: {e}")
            # On error, return original kwargs
            return kwargs
    
    async def _apply_deployment_transformations(
        self,
        kwargs: Dict[str, Any],
        tenant_id: Optional[str],
        organization_id: Optional[str],
        call_type: Optional[CallTypes]
    ) -> Dict[str, Any]:
        """
        Apply deployment-specific transformations based on tenant configuration.
        
        This can be used to:
        - Add tenant-specific parameters
        - Modify model parameters based on tenant settings
        - Apply custom transformations
        
        Args:
            kwargs: Request kwargs
            tenant_id: Tenant ID
            organization_id: Organization ID
            call_type: Type of call
        
        Returns:
            Modified kwargs
        """
        # Placeholder for deployment-specific transformation logic
        # Can be extended based on specific requirements
        
        # Example: Add tenant-specific metadata to the request
        if "metadata" not in kwargs:
            kwargs["metadata"] = {}
        
        if tenant_id:
            kwargs["metadata"]["tenant_id"] = tenant_id
        if organization_id:
            kwargs["metadata"]["organization_id"] = organization_id
        
        return kwargs
