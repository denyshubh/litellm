"""
Common Module

Provides shared utilities, error handling, and resilience patterns.

Components:
- CircuitBreaker: Circuit breaker pattern for external service calls
- RetryPolicy: Configurable retry with exponential backoff
- ResilientService: Combined circuit breaker and retry for service calls
- Health check utilities and endpoints

Requirements: 22.x
"""

from litellm_custom_enterprise.common.resilience import (
    CircuitBreaker,
    CircuitBreakerError,
    CircuitState,
    ResilientService,
    RetryPolicy,
    get_resilient_service,
    reset_all_services,
)

from litellm_custom_enterprise.common.health import (
    router as health_router,
    init_health_handlers,
    check_database_health,
    check_redis_health,
    check_external_service_health,
    determine_overall_status,
    register_external_service,
    unregister_external_service,
)

__all__ = [
    # Resilience patterns
    "CircuitBreaker",
    "CircuitBreakerError",
    "CircuitState",
    "RetryPolicy",
    "ResilientService",
    "get_resilient_service",
    "reset_all_services",
    # Health check
    "health_router",
    "init_health_handlers",
    "check_database_health",
    "check_redis_health",
    "check_external_service_health",
    "determine_overall_status",
    "register_external_service",
    "unregister_external_service",
]
