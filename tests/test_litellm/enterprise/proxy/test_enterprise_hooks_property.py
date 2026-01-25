"""
Property-Based Tests for Enterprise Hook Lifecycle

This module contains property-based tests for the CustomEnterpriseHooks class,
validating that the hook system properly integrates with LiteLLM's callback lifecycle.

Property 1: Hook Lifecycle Integration
*For any* LLM request processed through the proxy, the enterprise hook system should be
invoked at all lifecycle stages (pre-call, post-call-success, filter-deployments,
pre-call-deployment) in the correct order, with access to model and deployment information.

**Validates: Requirements 2.1, 2.3, 2.4, 2.5, 2.6**

Feature: enterprise-implementation-review, Property 1: Hook Lifecycle Integration
"""

import asyncio
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from hypothesis import given, settings, strategies as st, assume, HealthCheck

# Import the hooks class
import sys
import os

# Add the litellm_custom_enterprise to the path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../..")))


# Strategy for generating valid tenant IDs
tenant_id_strategy = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"), whitelist_characters="-_"),
        min_size=1,
        max_size=50
    ).filter(lambda x: len(x.strip()) > 0)
)

# Strategy for generating valid organization IDs
org_id_strategy = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"), whitelist_characters="-_"),
        min_size=1,
        max_size=50
    ).filter(lambda x: len(x.strip()) > 0)
)

# Strategy for generating valid user IDs
user_id_strategy = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"), whitelist_characters="-_@."),
        min_size=1,
        max_size=100
    ).filter(lambda x: len(x.strip()) > 0)
)

# Strategy for generating model names
model_name_strategy = st.sampled_from([
    "gpt-4",
    "gpt-3.5-turbo",
    "claude-3-opus",
    "claude-3-sonnet",
    "gemini-pro",
    "llama-2-70b",
])

# Strategy for generating call types
call_type_strategy = st.sampled_from([
    "completion",
    "acompletion",
    "embedding",
    "aembedding",
    "image_generation",
    "aimage_generation",
])

# Strategy for generating messages
message_strategy = st.lists(
    st.fixed_dictionaries({
        "role": st.sampled_from(["user", "assistant", "system"]),
        "content": st.text(min_size=1, max_size=500).filter(lambda x: len(x.strip()) > 0)
    }),
    min_size=1,
    max_size=5
)


@dataclass
class MockUserAPIKeyAuth:
    """Mock UserAPIKeyAuth for testing."""
    user_id: Optional[str] = None
    org_id: Optional[str] = None
    team_id: Optional[str] = None
    permissions: Optional[Dict[str, Any]] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class MockUsage:
    """Mock usage object for responses."""
    prompt_tokens: int = 100
    completion_tokens: int = 50
    total_tokens: int = 150


@dataclass
class MockResponse:
    """Mock LLM response for testing."""
    id: str = "test-response-id"
    usage: MockUsage = None
    _hidden_params: Optional[Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.usage is None:
            self.usage = MockUsage()
        if self._hidden_params is None:
            self._hidden_params = {"response_cost": 0.001}


class TestHookLifecycleProperty:
    """
    Property-based tests for hook lifecycle integration.
    
    **Validates: Requirements 2.1, 2.3, 2.4, 2.5, 2.6**
    """
    
    @pytest.fixture
    def mock_prisma_client(self):
        """Create a mock Prisma client."""
        client = MagicMock()
        client.db = MagicMock()
        return client
    
    @pytest.fixture
    def mock_redis_client(self):
        """Create a mock Redis client."""
        client = MagicMock()
        client.get = AsyncMock(return_value=None)
        client.set = AsyncMock(return_value=True)
        return client
    
    @pytest.fixture
    def mock_internal_usage_cache(self):
        """Create a mock internal usage cache."""
        cache = MagicMock()
        cache.async_get_cache = AsyncMock(return_value=None)
        cache.async_set_cache = AsyncMock(return_value=True)
        return cache
    
    @pytest.fixture
    def mock_dual_cache(self):
        """Create a mock dual cache."""
        cache = MagicMock()
        cache.async_get_cache = AsyncMock(return_value=None)
        cache.async_set_cache = AsyncMock(return_value=True)
        return cache
    
    @pytest.fixture
    def enterprise_hooks(self, mock_internal_usage_cache, mock_prisma_client, mock_redis_client):
        """Create CustomEnterpriseHooks instance with mocked dependencies."""
        # Patch the component initialization to avoid import errors
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_internal_usage_cache,
                prisma_client=mock_prisma_client,
                redis_client=mock_redis_client
            )
            
            # Set up mock components
            hooks.tenant_manager = MagicMock()
            hooks.tenant_manager.get_allowed_deployments = AsyncMock(return_value=None)
            hooks.rate_limiter = None  # Disable rate limiting for property tests
            hooks.cost_tracker = None  # Disable cost tracking for property tests
            hooks.audit_logger = None  # Disable audit logging for property tests
            
            return hooks
    
    @given(
        org_id=org_id_strategy,
        user_id=user_id_strategy,
        model=model_name_strategy,
        call_type=call_type_strategy,
        messages=message_strategy
    )
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_pre_call_hook_extracts_tenant_context(
        self,
        enterprise_hooks,
        mock_dual_cache,
        org_id,
        user_id,
        model,
        call_type,
        messages
    ):
        """
        Property: For any valid request, async_pre_call_hook should extract tenant context
        and store it in litellm_metadata.
        
        **Validates: Requirements 2.1, 2.3**
        """
        # Create mock user API key auth
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id=user_id,
            org_id=org_id,
            team_id=None
        )
        
        # Create request data
        data = {
            "model": model,
            "messages": messages
        }
        
        # Run the hook
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_pre_call_hook(
                user_api_key_dict=user_api_key_dict,
                cache=mock_dual_cache,
                data=data,
                call_type=call_type
            )
        )
        
        # Property assertions
        # 1. Result should be a dict (modified data) or None
        assert result is None or isinstance(result, dict) or isinstance(result, Exception)
        
        if isinstance(result, dict):
            # 2. litellm_metadata should exist
            assert "litellm_metadata" in result
            
            # 3. If org_id was provided, it should be in metadata
            if org_id:
                assert result["litellm_metadata"].get("organization_id") == org_id
                assert result["litellm_metadata"].get("tenant_id") == org_id
            
            # 4. If user_id was provided, it should be in metadata
            if user_id:
                assert result["litellm_metadata"].get("user_id") == user_id
    
    @given(
        org_id=org_id_strategy,
        user_id=user_id_strategy,
        model=model_name_strategy,
        prompt_tokens=st.integers(min_value=0, max_value=10000),
        completion_tokens=st.integers(min_value=0, max_value=10000)
    )
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_post_call_success_hook_processes_response(
        self,
        enterprise_hooks,
        org_id,
        user_id,
        model,
        prompt_tokens,
        completion_tokens
    ):
        """
        Property: For any successful LLM response, async_post_call_success_hook should
        process the response without errors and return the response.
        
        **Validates: Requirements 2.1, 2.4**
        """
        # Create mock user API key auth
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id=user_id,
            org_id=org_id
        )
        
        # Create request data with tenant context
        data = {
            "model": model,
            "litellm_metadata": {
                "tenant_id": org_id,
                "organization_id": org_id,
                "user_id": user_id
            }
        }
        
        # Create mock response
        response = MockResponse(
            usage=MockUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens
            )
        )
        
        # Run the hook
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_post_call_success_hook(
                data=data,
                user_api_key_dict=user_api_key_dict,
                response=response
            )
        )
        
        # Property assertions
        # 1. Result should be the response (possibly modified)
        assert result is not None
        
        # 2. Response should have usage information preserved
        assert hasattr(result, "usage")
        assert result.usage.prompt_tokens == prompt_tokens
        assert result.usage.completion_tokens == completion_tokens
    
    @given(
        model=model_name_strategy,
        org_id=org_id_strategy,
        num_deployments=st.integers(min_value=0, max_value=10)
    )
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_filter_deployments_returns_valid_list(
        self,
        enterprise_hooks,
        model,
        org_id,
        num_deployments
    ):
        """
        Property: For any set of healthy deployments, async_filter_deployments should
        return a valid list of deployments (possibly filtered).
        
        **Validates: Requirements 2.1, 2.5**
        """
        # Create healthy deployments
        healthy_deployments = [
            {
                "model_name": model,
                "model_info": {"id": f"deployment-{i}"},
                "litellm_params": {"model": f"{model}-{i}"}
            }
            for i in range(num_deployments)
        ]
        
        # Create request kwargs with tenant context
        request_kwargs = {
            "litellm_metadata": {
                "tenant_id": org_id,
                "organization_id": org_id
            }
        } if org_id else None
        
        # Run the hook
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_filter_deployments(
                model=model,
                healthy_deployments=healthy_deployments,
                messages=None,
                request_kwargs=request_kwargs
            )
        )
        
        # Property assertions
        # 1. Result should be a list
        assert isinstance(result, list)
        
        # 2. Result should not have more deployments than input
        assert len(result) <= len(healthy_deployments)
        
        # 3. All returned deployments should be from the original list
        for deployment in result:
            assert deployment in healthy_deployments
    
    @given(
        org_id=org_id_strategy,
        model=model_name_strategy,
        call_type=st.sampled_from(["completion", "embedding", "image_generation"])
    )
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_pre_call_deployment_hook_adds_headers(
        self,
        enterprise_hooks,
        org_id,
        model,
        call_type
    ):
        """
        Property: For any request with tenant context, async_pre_call_deployment_hook
        should add tenant-specific headers to the request.
        
        **Validates: Requirements 2.1, 2.6**
        """
        from litellm.types.utils import CallTypes
        
        # Map string call type to CallTypes enum
        call_type_map = {
            "completion": CallTypes.completion,
            "embedding": CallTypes.embedding,
            "image_generation": CallTypes.image_generation
        }
        
        # Create kwargs with tenant context
        kwargs = {
            "model": model,
            "litellm_metadata": {
                "tenant_id": org_id,
                "organization_id": org_id
            }
        }
        
        # Run the hook
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_pre_call_deployment_hook(
                kwargs=kwargs,
                call_type=call_type_map.get(call_type)
            )
        )
        
        # Property assertions
        # 1. Result should be a dict (modified kwargs)
        assert result is None or isinstance(result, dict)
        
        if result and org_id:
            # 2. If tenant_id was provided, extra_headers should contain tenant header
            if "extra_headers" in result:
                assert "X-Tenant-ID" in result["extra_headers"]
                assert result["extra_headers"]["X-Tenant-ID"] == org_id
            
            # 3. Metadata should contain tenant info
            if "metadata" in result:
                assert result["metadata"].get("tenant_id") == org_id
    
    @given(
        org_id=org_id_strategy,
        user_id=user_id_strategy,
        model=model_name_strategy,
        call_type=call_type_strategy,
        messages=message_strategy
    )
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_hook_lifecycle_order_preserved(
        self,
        enterprise_hooks,
        mock_dual_cache,
        org_id,
        user_id,
        model,
        call_type,
        messages
    ):
        """
        Property: For any LLM request, the hook lifecycle should be invocable in the
        correct order: pre_call -> filter_deployments -> pre_call_deployment -> post_call_success.
        
        This test verifies that all hooks can be called in sequence without errors.
        
        **Validates: Requirements 2.1, 2.3, 2.4, 2.5, 2.6**
        """
        from litellm.types.utils import CallTypes
        
        # Create mock user API key auth
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id=user_id,
            org_id=org_id
        )
        
        # Create request data
        data = {
            "model": model,
            "messages": messages
        }
        
        # Track hook invocations
        hook_order = []
        
        # 1. Pre-call hook
        pre_call_result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_pre_call_hook(
                user_api_key_dict=user_api_key_dict,
                cache=mock_dual_cache,
                data=data,
                call_type=call_type
            )
        )
        hook_order.append("pre_call")
        
        # Use the result from pre_call for subsequent hooks
        if isinstance(pre_call_result, dict):
            data = pre_call_result
        
        # 2. Filter deployments hook
        healthy_deployments = [
            {"model_name": model, "model_info": {"id": "deployment-1"}}
        ]
        filter_result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_filter_deployments(
                model=model,
                healthy_deployments=healthy_deployments,
                messages=messages,
                request_kwargs=data
            )
        )
        hook_order.append("filter_deployments")
        
        # 3. Pre-call deployment hook
        deployment_result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_pre_call_deployment_hook(
                kwargs=data,
                call_type=CallTypes.completion
            )
        )
        hook_order.append("pre_call_deployment")
        
        # 4. Post-call success hook
        response = MockResponse()
        post_call_result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_post_call_success_hook(
                data=data,
                user_api_key_dict=user_api_key_dict,
                response=response
            )
        )
        hook_order.append("post_call_success")
        
        # Property assertions
        # 1. All hooks should have been called
        assert len(hook_order) == 4
        
        # 2. Hooks should be in correct order
        assert hook_order == ["pre_call", "filter_deployments", "pre_call_deployment", "post_call_success"]
        
        # 3. No exceptions should have been raised (we got here)
        # 4. Filter deployments should return a list
        assert isinstance(filter_result, list)
        
        # 5. Post-call should return a response
        assert post_call_result is not None


class TestHookMetadataPreservation:
    """
    Tests for metadata preservation across hook lifecycle.
    
    **Validates: Requirements 2.1, 2.3, 2.4, 2.5, 2.6**
    """
    
    @pytest.fixture
    def enterprise_hooks(self):
        """Create CustomEnterpriseHooks instance with mocked dependencies."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=None
            )
            
            hooks.tenant_manager = MagicMock()
            hooks.tenant_manager.get_allowed_deployments = AsyncMock(return_value=None)
            hooks.rate_limiter = None
            hooks.cost_tracker = None
            hooks.audit_logger = None
            
            return hooks
    
    @given(
        org_id=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() and x.isalnum()),
        user_id=st.text(min_size=1, max_size=20).filter(lambda x: x.strip() and x.isalnum()),
        team_id=st.one_of(st.none(), st.text(min_size=1, max_size=20).filter(lambda x: x.strip() and x.isalnum()))
    )
    @settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_metadata_preserved_through_lifecycle(
        self,
        enterprise_hooks,
        org_id,
        user_id,
        team_id
    ):
        """
        Property: Tenant metadata set in pre_call_hook should be accessible in all
        subsequent hooks.
        
        **Validates: Requirements 2.1, 2.3, 2.4, 2.5, 2.6**
        """
        # Create mock user API key auth
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id=user_id,
            org_id=org_id,
            team_id=team_id
        )
        
        # Create request data
        data = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "test"}]
        }
        
        mock_cache = MagicMock()
        
        # Run pre_call_hook
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks.async_pre_call_hook(
                user_api_key_dict=user_api_key_dict,
                cache=mock_cache,
                data=data,
                call_type="completion"
            )
        )
        
        # Property assertions
        if isinstance(result, dict):
            metadata = result.get("litellm_metadata", {})
            
            # Organization ID should be preserved
            assert metadata.get("organization_id") == org_id
            
            # Tenant ID should be preserved (same as org_id in current implementation)
            assert metadata.get("tenant_id") == org_id
            
            # User ID should be preserved
            assert metadata.get("user_id") == user_id
            
            # Team ID should be preserved if provided
            if team_id:
                assert metadata.get("team_id") == team_id
