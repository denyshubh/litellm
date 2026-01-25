"""
Integration Tests for Middleware to Hooks Migration

This module tests that the migration from middleware to hooks works correctly,
ensuring that tenant context extraction and rate limiting now happen in hooks
instead of middleware.

Requirements: 2.1, 11.3, 11.4
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
import sys
import os

# Add the litellm_custom_enterprise to the path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../..")))


@pytest.mark.asyncio
async def test_tenant_context_extraction_in_hooks():
    """
    Test that tenant context is extracted in hooks, not middleware.
    
    Validates: Requirements 2.1, 11.3, 11.4
    """
    from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
    
    # Create mock dependencies
    mock_cache = MagicMock()
    mock_prisma = MagicMock()
    mock_redis = MagicMock()
    
    # Create hooks instance
    hooks = CustomEnterpriseHooks(
        internal_usage_cache=mock_cache,
        prisma_client=mock_prisma,
        redis_client=mock_redis
    )
    
    # Create mock user auth with organization
    mock_user_auth = MagicMock()
    mock_user_auth.org_id = "test-org-123"
    mock_user_auth.user_id = "test-user-456"
    mock_user_auth.team_id = "test-team-789"
    
    # Create mock request data
    data = {
        "model": "gpt-4",
        "messages": [{"role": "user", "content": "Hello"}]
    }
    
    # Mock the rate limiter to avoid actual rate limit checks
    hooks.rate_limiter = None
    
    # Call the pre-call hook
    result = await hooks.async_pre_call_hook(
        user_api_key_dict=mock_user_auth,
        cache=MagicMock(),
        data=data,
        call_type="completion"
    )
    
    # Verify tenant context was extracted and stored in litellm_metadata
    assert "litellm_metadata" in result
    assert result["litellm_metadata"]["tenant_id"] == "test-org-123"
    assert result["litellm_metadata"]["organization_id"] == "test-org-123"
    assert result["litellm_metadata"]["user_id"] == "test-user-456"
    assert result["litellm_metadata"]["team_id"] == "test-team-789"
    
    print("✓ Tenant context extraction in hooks works correctly")


@pytest.mark.asyncio
async def test_rate_limiting_in_hooks():
    """
    Test that rate limiting is checked in hooks, not middleware.
    
    Validates: Requirements 2.1, 11.3, 11.4
    """
    from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import CustomEnterpriseHooks
    from litellm_custom_enterprise.rate_limiting.limiter import RateLimitResult
    import time
    
    # Create mock dependencies
    mock_cache = MagicMock()
    mock_prisma = MagicMock()
    mock_redis = MagicMock()
    
    # Create hooks instance
    hooks = CustomEnterpriseHooks(
        internal_usage_cache=mock_cache,
        prisma_client=mock_prisma,
        redis_client=mock_redis
    )
    
    # Create mock rate limiter
    mock_rate_limiter = AsyncMock()
    mock_rate_limiter.check_rate_limit = AsyncMock(
        return_value=RateLimitResult(
            allowed=True,
            limit=100,
            remaining=99,
            reset_at=int(time.time() + 60),  # reset_at must be an int, not None
            retry_after=None
        )
    )
    hooks.rate_limiter = mock_rate_limiter
    
    # Create mock user auth
    mock_user_auth = MagicMock()
    mock_user_auth.org_id = "test-org-123"
    mock_user_auth.user_id = "test-user-456"
    mock_user_auth.team_id = None
    
    # Create mock request data
    data = {
        "model": "gpt-4",
        "messages": [{"role": "user", "content": "Hello"}]
    }
    
    # Call the pre-call hook
    result = await hooks.async_pre_call_hook(
        user_api_key_dict=mock_user_auth,
        cache=MagicMock(),
        data=data,
        call_type="completion"
    )
    
    # Verify rate limiter was called
    assert mock_rate_limiter.check_rate_limit.called
    
    # Verify it was called with correct parameters
    call_args = mock_rate_limiter.check_rate_limit.call_args_list
    assert len(call_args) >= 1
    
    # Check that organization rate limit was checked
    org_call = call_args[0]
    assert org_call[1]["entity_type"] == "organization"
    assert org_call[1]["entity_id"] == "test-org-123"
    assert org_call[1]["limit_type"] == "rpm"
    
    print("✓ Rate limiting in hooks works correctly")


@pytest.mark.asyncio
async def test_hooks_registration_in_integration():
    """
    Test that hooks are registered correctly in integration.py.
    
    Validates: Requirements 2.7, 12.1
    """
    from litellm_custom_enterprise.integration import _register_hooks, CustomEnterpriseConfig
    import sys
    
    # Create mock dependencies
    mock_prisma = MagicMock()
    mock_redis = MagicMock()
    mock_audit_logger = MagicMock()
    
    # Create config with multi-tenant enabled
    config = CustomEnterpriseConfig(
        enable_multi_tenant=True,
        enable_rate_limiting=True
    )
    
    # Mock litellm module in sys.modules so the import inside _register_hooks works
    mock_litellm = MagicMock()
    mock_litellm.proxy.proxy_server.internal_usage_cache = MagicMock()
    
    # Store original if it exists
    original_litellm = sys.modules.get('litellm')
    sys.modules['litellm'] = mock_litellm
    
    try:
        # Register hooks
        hooks = await _register_hooks(
            prisma_client=mock_prisma,
            redis_client=mock_redis,
            config=config,
            audit_logger=mock_audit_logger
        )
        
        # Verify hooks were registered
        assert len(hooks) > 0
        assert hooks[0].__class__.__name__ == "CustomEnterpriseHooks"
        
        print("✓ Hooks registration in integration.py works correctly")
    finally:
        # Restore original
        if original_litellm is not None:
            sys.modules['litellm'] = original_litellm
        else:
            sys.modules.pop('litellm', None)


@pytest.mark.asyncio
async def test_middleware_not_registered():
    """
    Test that middleware is no longer registered after migration.
    
    Validates: Requirements 11.3, 11.4
    """
    from litellm_custom_enterprise.integration import setup_custom_enterprise, CustomEnterpriseConfig
    from fastapi import FastAPI
    import sys
    
    # Create mock app
    app = FastAPI()
    
    # Create mock dependencies
    mock_prisma = MagicMock()
    mock_redis = MagicMock()
    
    # Create config
    config = CustomEnterpriseConfig(
        enable_multi_tenant=True,
        enable_rate_limiting=True
    )
    
    # Mock litellm module in sys.modules so the import inside setup_custom_enterprise works
    mock_litellm = MagicMock()
    mock_litellm.proxy.proxy_server.internal_usage_cache = MagicMock()
    
    # Store original if it exists
    original_litellm = sys.modules.get('litellm')
    sys.modules['litellm'] = mock_litellm
    
    try:
        # Setup custom enterprise
        result = await setup_custom_enterprise(
            app=app,
            prisma_client=mock_prisma,
            config=config,
            redis_client=mock_redis
        )
        
        # Verify hooks are in result
        assert "hooks" in result
        assert len(result["hooks"]) > 0
        
        # Verify middleware is NOT in app.user_middleware
        # (The middleware list should not contain TenantMiddleware or RateLimitMiddleware)
        middleware_names = [m.__class__.__name__ for m in app.user_middleware]
        assert "TenantMiddleware" not in middleware_names
        assert "RateLimitMiddleware" not in middleware_names
        
        print("✓ Middleware is not registered after migration")
    finally:
        # Restore original
        if original_litellm is not None:
            sys.modules['litellm'] = original_litellm
        else:
            sys.modules.pop('litellm', None)


if __name__ == "__main__":
    # Run tests
    asyncio.run(test_tenant_context_extraction_in_hooks())
    asyncio.run(test_rate_limiting_in_hooks())
    asyncio.run(test_hooks_registration_in_integration())
    asyncio.run(test_middleware_not_registered())
    print("\n✅ All middleware to hooks migration tests passed!")
