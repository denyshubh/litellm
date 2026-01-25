"""
Unit Tests for Enterprise Hook Methods

This module contains unit tests for the CustomEnterpriseHooks class methods,
testing specific functionality like tenant context extraction, rate limit checking,
cost tracking, and deployment filtering.

Requirements: 2.1, 2.3, 2.4, 2.5, 2.6
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest

# Add the litellm_custom_enterprise to the path
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../..")))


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


class TestTenantContextExtraction:
    """
    Unit tests for tenant context extraction.
    
    **Validates: Requirements 2.1, 11.3, 11.4**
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
            
            return hooks
    
    def test_extract_tenant_context_with_org_id(self, enterprise_hooks):
        """Test extracting tenant context when org_id is present."""
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id="user-123",
            org_id="org-456",
            team_id="team-789"
        )
        
        tenant_id, organization_id = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks._extract_tenant_context(user_api_key_dict)
        )
        
        assert organization_id == "org-456"
        assert tenant_id == "org-456"  # Currently tenant_id == org_id
    
    def test_extract_tenant_context_without_org_id(self, enterprise_hooks):
        """Test extracting tenant context when org_id is None."""
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id="user-123",
            org_id=None,
            team_id="team-789"
        )
        
        tenant_id, organization_id = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks._extract_tenant_context(user_api_key_dict)
        )
        
        assert organization_id is None
        assert tenant_id is None
    
    def test_extract_tenant_context_with_empty_string(self, enterprise_hooks):
        """Test extracting tenant context when org_id is empty string."""
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id="user-123",
            org_id="",
            team_id="team-789"
        )
        
        tenant_id, organization_id = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks._extract_tenant_context(user_api_key_dict)
        )
        
        assert organization_id == ""
        assert tenant_id == ""


class TestRateLimitChecking:
    """
    Unit tests for rate limit checking.
    
    **Validates: Requirements 2.1, 2.3**
    """
    
    @pytest.fixture
    def enterprise_hooks_with_rate_limiter(self):
        """Create CustomEnterpriseHooks instance with mocked rate limiter."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            mock_redis = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=mock_redis
            )
            
            # Create mock rate limiter
            mock_rate_limiter = MagicMock()
            mock_rate_limiter.check_rate_limit = AsyncMock()
            hooks.rate_limiter = mock_rate_limiter
            
            return hooks
    
    def test_check_rate_limits_organization_only(self, enterprise_hooks_with_rate_limiter):
        """Test rate limit checking for organization only."""
        from litellm_custom_enterprise.rate_limiting.limiter import RateLimitResult
        
        # Mock successful rate limit check
        mock_result = RateLimitResult(
            allowed=True,
            limit=100,
            remaining=90,
            reset_at=int(time.time()) + 60,
            retry_after=None
        )
        enterprise_hooks_with_rate_limiter.rate_limiter.check_rate_limit.return_value = mock_result
        
        # Run the check
        asyncio.get_event_loop().run_until_complete(
            enterprise_hooks_with_rate_limiter._check_rate_limits(
                organization_id="org-123",
                team_id=None,
                user_id=None,
                check_rpm=True,
                check_tpm=False
            )
        )
        
        # Verify rate limiter was called once for organization
        assert enterprise_hooks_with_rate_limiter.rate_limiter.check_rate_limit.call_count == 1
        call_args = enterprise_hooks_with_rate_limiter.rate_limiter.check_rate_limit.call_args
        assert call_args[1]["entity_type"] == "organization"
        assert call_args[1]["entity_id"] == "org-123"
        assert call_args[1]["limit_type"] == "rpm"
    
    def test_check_rate_limits_all_levels(self, enterprise_hooks_with_rate_limiter):
        """Test rate limit checking for organization, team, and user."""
        from litellm_custom_enterprise.rate_limiting.limiter import RateLimitResult
        import time
        
        # Mock successful rate limit check
        mock_result = RateLimitResult(
            allowed=True,
            limit=100,
            remaining=90,
            reset_at=int(time.time()) + 60,
            retry_after=None
        )
        enterprise_hooks_with_rate_limiter.rate_limiter.check_rate_limit.return_value = mock_result
        
        # Run the check
        asyncio.get_event_loop().run_until_complete(
            enterprise_hooks_with_rate_limiter._check_rate_limits(
                organization_id="org-123",
                team_id="team-456",
                user_id="user-789",
                check_rpm=True,
                check_tpm=False
            )
        )
        
        # Verify rate limiter was called three times (org, team, user)
        assert enterprise_hooks_with_rate_limiter.rate_limiter.check_rate_limit.call_count == 3
        
        # Check each call
        calls = enterprise_hooks_with_rate_limiter.rate_limiter.check_rate_limit.call_args_list
        
        # Organization call
        assert calls[0][1]["entity_type"] == "organization"
        assert calls[0][1]["entity_id"] == "org-123"
        
        # Team call
        assert calls[1][1]["entity_type"] == "team"
        assert calls[1][1]["entity_id"] == "team-456"
        
        # User call
        assert calls[2][1]["entity_type"] == "user"
        assert calls[2][1]["entity_id"] == "user-789"
    
    def test_check_rate_limits_exceeded(self, enterprise_hooks_with_rate_limiter):
        """Test rate limit checking when limit is exceeded."""
        from litellm_custom_enterprise.rate_limiting.limiter import (
            RateLimitResult,
            RateLimitExceededError
        )
        import time
        
        # Mock rate limit exceeded
        mock_result = RateLimitResult(
            allowed=False,
            limit=100,
            remaining=0,
            reset_at=int(time.time()) + 60,
            retry_after=30
        )
        enterprise_hooks_with_rate_limiter.rate_limiter.check_rate_limit.return_value = mock_result
        
        # Run the check and expect exception
        with pytest.raises(RateLimitExceededError) as exc_info:
            asyncio.get_event_loop().run_until_complete(
                enterprise_hooks_with_rate_limiter._check_rate_limits(
                    organization_id="org-123",
                    team_id=None,
                    user_id=None,
                    check_rpm=True,
                    check_tpm=False
                )
            )
        
        # Verify exception details
        assert exc_info.value.entity_type == "organization"
        assert exc_info.value.entity_id == "org-123"
        assert exc_info.value.limit_type == "rpm"
    
    def test_check_rate_limits_no_rate_limiter(self):
        """Test rate limit checking when rate limiter is not configured."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=None
            )
            
            hooks.rate_limiter = None
            
            # Should not raise exception when rate limiter is None
            asyncio.get_event_loop().run_until_complete(
                hooks._check_rate_limits(
                    organization_id="org-123",
                    team_id=None,
                    user_id=None,
                    check_rpm=True,
                    check_tpm=False
                )
            )


class TestCostTracking:
    """
    Unit tests for cost tracking.
    
    **Validates: Requirements 2.1, 2.4**
    """
    
    @pytest.fixture
    def enterprise_hooks_with_cost_tracker(self):
        """Create CustomEnterpriseHooks instance with mocked cost tracker."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=None
            )
            
            # Create mock cost tracker
            mock_cost_tracker = MagicMock()
            mock_cost_tracker._record_cost = AsyncMock()
            hooks.cost_tracker = mock_cost_tracker
            
            return hooks
    
    def test_track_cost_with_response_cost(self, enterprise_hooks_with_cost_tracker):
        """Test cost tracking when response includes cost."""
        data = {
            "model": "gpt-4",
            "start_time": "2024-01-01T00:00:00Z"
        }
        
        response = MockResponse(
            usage=MockUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
            _hidden_params={"response_cost": 0.005}
        )
        
        asyncio.get_event_loop().run_until_complete(
            enterprise_hooks_with_cost_tracker._track_cost(
                data=data,
                response=response,
                organization_id="org-123",
                team_id="team-456",
                user_id="user-789"
            )
        )
        
        # Verify cost tracker was called
        assert enterprise_hooks_with_cost_tracker.cost_tracker._record_cost.called
        call_args = enterprise_hooks_with_cost_tracker.cost_tracker._record_cost.call_args
        assert call_args[1]["organization_id"] == "org-123"
        assert call_args[1]["team_id"] == "team-456"
        assert call_args[1]["user_id"] == "user-789"
        assert call_args[1]["cost"] == 0.005
        assert call_args[1]["model"] == "gpt-4"
    
    def test_calculate_cost_from_hidden_params(self, enterprise_hooks_with_cost_tracker):
        """Test cost calculation from response hidden params."""
        data = {"model": "gpt-4"}
        response = MockResponse(_hidden_params={"response_cost": 0.0123})
        
        cost = enterprise_hooks_with_cost_tracker._calculate_cost(data, response)
        
        assert cost == 0.0123
    
    def test_calculate_cost_with_litellm(self, enterprise_hooks_with_cost_tracker):
        """Test cost calculation using LiteLLM's completion_cost."""
        data = {"model": "gpt-4"}
        response = MockResponse(
            usage=MockUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150),
            _hidden_params={}  # No response_cost
        )
        
        with patch('litellm.completion_cost') as mock_completion_cost:
            mock_completion_cost.return_value = 0.0075
            
            cost = enterprise_hooks_with_cost_tracker._calculate_cost(data, response)
            
            assert cost == 0.0075
            mock_completion_cost.assert_called_once_with(
                model="gpt-4",
                prompt_tokens=100,
                completion_tokens=50
            )
    
    def test_extract_tokens_from_response(self, enterprise_hooks_with_cost_tracker):
        """Test extracting token counts from response."""
        response = MockResponse(
            usage=MockUsage(prompt_tokens=123, completion_tokens=456, total_tokens=579)
        )
        
        tokens = enterprise_hooks_with_cost_tracker._extract_tokens(response)
        
        assert tokens["prompt_tokens"] == 123
        assert tokens["completion_tokens"] == 456
        assert tokens["total_tokens"] == 579
    
    def test_extract_tokens_no_usage(self, enterprise_hooks_with_cost_tracker):
        """Test extracting tokens when response has no usage."""
        response = MagicMock()
        response.usage = None
        
        tokens = enterprise_hooks_with_cost_tracker._extract_tokens(response)
        
        assert tokens["prompt_tokens"] == 0
        assert tokens["completion_tokens"] == 0
        assert tokens["total_tokens"] == 0
    
    def test_track_cost_no_cost_tracker(self):
        """Test cost tracking when cost tracker is not configured."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=None
            )
            
            hooks.cost_tracker = None
            
            data = {"model": "gpt-4"}
            response = MockResponse()
            
            # Should not raise exception when cost tracker is None
            asyncio.get_event_loop().run_until_complete(
                hooks._track_cost(
                    data=data,
                    response=response,
                    organization_id="org-123",
                    team_id=None,
                    user_id=None
                )
            )


class TestDeploymentFiltering:
    """
    Unit tests for deployment filtering.
    
    **Validates: Requirements 2.1, 2.5**
    """
    
    @pytest.fixture
    def enterprise_hooks_with_tenant_manager(self):
        """Create CustomEnterpriseHooks instance with mocked tenant manager."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=None
            )
            
            # Create mock tenant manager
            mock_tenant_manager = MagicMock()
            mock_tenant_manager.get_allowed_deployments = AsyncMock()
            hooks.tenant_manager = mock_tenant_manager
            
            return hooks
    
    def test_filter_deployments_no_restrictions(self, enterprise_hooks_with_tenant_manager):
        """Test deployment filtering when no restrictions exist."""
        # Mock no restrictions
        enterprise_hooks_with_tenant_manager.tenant_manager.get_allowed_deployments.return_value = None
        
        healthy_deployments = [
            {"model_name": "gpt-4", "model_info": {"id": "deployment-1"}},
            {"model_name": "gpt-4", "model_info": {"id": "deployment-2"}},
            {"model_name": "gpt-4", "model_info": {"id": "deployment-3"}},
        ]
        
        request_kwargs = {
            "litellm_metadata": {
                "tenant_id": "tenant-123",
                "organization_id": "org-456"
            }
        }
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks_with_tenant_manager.async_filter_deployments(
                model="gpt-4",
                healthy_deployments=healthy_deployments,
                messages=None,
                request_kwargs=request_kwargs
            )
        )
        
        # Should return all deployments when no restrictions
        assert len(result) == 3
        assert result == healthy_deployments
    
    def test_filter_deployments_with_restrictions(self, enterprise_hooks_with_tenant_manager):
        """Test deployment filtering with tenant restrictions."""
        # Mock allowed deployments
        enterprise_hooks_with_tenant_manager.tenant_manager.get_allowed_deployments.return_value = [
            "deployment-1",
            "deployment-3"
        ]
        
        healthy_deployments = [
            {"model_name": "gpt-4", "model_info": {"id": "deployment-1"}},
            {"model_name": "gpt-4", "model_info": {"id": "deployment-2"}},
            {"model_name": "gpt-4", "model_info": {"id": "deployment-3"}},
        ]
        
        request_kwargs = {
            "litellm_metadata": {
                "tenant_id": "tenant-123",
                "organization_id": "org-456"
            }
        }
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks_with_tenant_manager.async_filter_deployments(
                model="gpt-4",
                healthy_deployments=healthy_deployments,
                messages=None,
                request_kwargs=request_kwargs
            )
        )
        
        # Should return only allowed deployments
        assert len(result) == 2
        assert result[0]["model_info"]["id"] == "deployment-1"
        assert result[1]["model_info"]["id"] == "deployment-3"
    
    def test_filter_deployments_no_tenant_context(self, enterprise_hooks_with_tenant_manager):
        """Test deployment filtering without tenant context."""
        healthy_deployments = [
            {"model_name": "gpt-4", "model_info": {"id": "deployment-1"}},
            {"model_name": "gpt-4", "model_info": {"id": "deployment-2"}},
        ]
        
        # No tenant context in request kwargs
        request_kwargs = {}
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks_with_tenant_manager.async_filter_deployments(
                model="gpt-4",
                healthy_deployments=healthy_deployments,
                messages=None,
                request_kwargs=request_kwargs
            )
        )
        
        # Should return all deployments when no tenant context
        assert len(result) == 2
        assert result == healthy_deployments
    
    def test_filter_deployments_empty_list(self, enterprise_hooks_with_tenant_manager):
        """Test deployment filtering with empty deployment list."""
        healthy_deployments = []
        
        request_kwargs = {
            "litellm_metadata": {
                "tenant_id": "tenant-123",
                "organization_id": "org-456"
            }
        }
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks_with_tenant_manager.async_filter_deployments(
                model="gpt-4",
                healthy_deployments=healthy_deployments,
                messages=None,
                request_kwargs=request_kwargs
            )
        )
        
        # Should return empty list
        assert len(result) == 0
        assert result == []
    
    def test_is_deployment_allowed_with_model_info_id(self, enterprise_hooks_with_tenant_manager):
        """Test checking if deployment is allowed using model_info.id."""
        deployment = {
            "model_name": "gpt-4",
            "model_info": {"id": "deployment-123"}
        }
        
        allowed_deployments = ["deployment-123", "deployment-456"]
        
        result = enterprise_hooks_with_tenant_manager._is_deployment_allowed(
            deployment, allowed_deployments
        )
        
        assert result is True
    
    def test_is_deployment_allowed_with_litellm_params(self, enterprise_hooks_with_tenant_manager):
        """Test checking if deployment is allowed using litellm_params.model."""
        deployment = {
            "model_name": "gpt-4",
            "litellm_params": {"model": "deployment-123"}
        }
        
        allowed_deployments = ["deployment-123", "deployment-456"]
        
        result = enterprise_hooks_with_tenant_manager._is_deployment_allowed(
            deployment, allowed_deployments
        )
        
        assert result is True
    
    def test_is_deployment_allowed_not_in_list(self, enterprise_hooks_with_tenant_manager):
        """Test checking if deployment is not allowed."""
        deployment = {
            "model_name": "gpt-4",
            "model_info": {"id": "deployment-999"}
        }
        
        allowed_deployments = ["deployment-123", "deployment-456"]
        
        result = enterprise_hooks_with_tenant_manager._is_deployment_allowed(
            deployment, allowed_deployments
        )
        
        assert result is False
    
    def test_is_deployment_allowed_no_id(self, enterprise_hooks_with_tenant_manager):
        """Test checking if deployment is allowed when no ID can be extracted."""
        deployment = {
            # No model_info, litellm_params, or model_name
        }
        
        allowed_deployments = ["deployment-123", "deployment-456"]
        
        result = enterprise_hooks_with_tenant_manager._is_deployment_allowed(
            deployment, allowed_deployments
        )
        
        # Should allow when ID cannot be determined
        assert result is True


class TestRequestTransformation:
    """
    Unit tests for request transformation.
    
    **Validates: Requirements 2.1, 2.3**
    """
    
    @pytest.fixture
    def enterprise_hooks(self):
        """Create CustomEnterpriseHooks instance."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=None
            )
            
            return hooks
    
    def test_transform_request_preserves_data(self, enterprise_hooks):
        """Test that request transformation preserves original data."""
        user_api_key_dict = MockUserAPIKeyAuth(
            user_id="user-123",
            org_id="org-456"
        )
        
        data = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "test"}],
            "temperature": 0.7
        }
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks._transform_request(data, user_api_key_dict)
        )
        
        # Should preserve all original fields
        assert result["model"] == "gpt-4"
        assert result["messages"] == [{"role": "user", "content": "test"}]
        assert result["temperature"] == 0.7


class TestDeploymentTransformation:
    """
    Unit tests for deployment-specific transformations.
    
    **Validates: Requirements 2.1, 2.6**
    """
    
    @pytest.fixture
    def enterprise_hooks(self):
        """Create CustomEnterpriseHooks instance."""
        with patch('litellm_custom_enterprise.proxy.hooks.enterprise_hooks.CustomEnterpriseHooks._initialize_components'):
            from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
            
            mock_cache = MagicMock()
            mock_prisma = MagicMock()
            
            hooks = CustomEnterpriseHooks(
                internal_usage_cache=mock_cache,
                prisma_client=mock_prisma,
                redis_client=None
            )
            
            return hooks
    
    def test_apply_deployment_transformations_adds_metadata(self, enterprise_hooks):
        """Test that deployment transformations add tenant metadata."""
        from litellm.types.utils import CallTypes
        
        kwargs = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "test"}]
        }
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks._apply_deployment_transformations(
                kwargs=kwargs,
                tenant_id="tenant-123",
                organization_id="org-456",
                call_type=CallTypes.completion
            )
        )
        
        # Should add metadata
        assert "metadata" in result
        assert result["metadata"]["tenant_id"] == "tenant-123"
        assert result["metadata"]["organization_id"] == "org-456"
    
    def test_apply_deployment_transformations_preserves_existing_metadata(self, enterprise_hooks):
        """Test that deployment transformations preserve existing metadata."""
        from litellm.types.utils import CallTypes
        
        kwargs = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "test"}],
            "metadata": {
                "custom_field": "custom_value"
            }
        }
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks._apply_deployment_transformations(
                kwargs=kwargs,
                tenant_id="tenant-123",
                organization_id="org-456",
                call_type=CallTypes.completion
            )
        )
        
        # Should preserve existing metadata and add new fields
        assert result["metadata"]["custom_field"] == "custom_value"
        assert result["metadata"]["tenant_id"] == "tenant-123"
        assert result["metadata"]["organization_id"] == "org-456"
    
    def test_apply_deployment_transformations_no_tenant(self, enterprise_hooks):
        """Test deployment transformations without tenant context."""
        from litellm.types.utils import CallTypes
        
        kwargs = {
            "model": "gpt-4",
            "messages": [{"role": "user", "content": "test"}]
        }
        
        result = asyncio.get_event_loop().run_until_complete(
            enterprise_hooks._apply_deployment_transformations(
                kwargs=kwargs,
                tenant_id=None,
                organization_id=None,
                call_type=CallTypes.completion
            )
        )
        
        # Should still add metadata dict but without tenant fields
        assert "metadata" in result
        assert "tenant_id" not in result["metadata"]
        assert "organization_id" not in result["metadata"]
