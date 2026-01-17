"""
Health Check Module

Provides health check endpoints for monitoring the enterprise module
and its dependencies (database, Redis, external services).

Requirements: 22.7
"""

import asyncio
import logging
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from litellm_custom_enterprise.types.common import (
    ComponentHealth,
    HealthCheckResponse,
    HealthStatus,
)

logger = logging.getLogger(__name__)

# Module version
__version__ = "1.0.0"

# Router for health endpoints
router = APIRouter(prefix="/custom/health", tags=["health"])

# Global references to clients (set during initialization)
_prisma_client: Optional[Any] = None
_redis_client: Optional[Any] = None
_external_services: Dict[str, Callable[[], Any]] = {}


def init_health_handlers(
    prisma_client: Optional[Any] = None,
    redis_client: Optional[Any] = None,
    external_services: Optional[Dict[str, Callable[[], Any]]] = None,
) -> None:
    """
    Initialize health check handlers with client references.
    
    Args:
        prisma_client: Prisma client for database connectivity checks
        redis_client: Redis client for cache connectivity checks
        external_services: Dict of service name to health check callable
    
    Requirements: 22.7
    """
    global _prisma_client, _redis_client, _external_services
    _prisma_client = prisma_client
    _redis_client = redis_client
    _external_services = external_services or {}
    logger.info("Health check handlers initialized")


async def check_database_health() -> ComponentHealth:
    """
    Check database connectivity.
    
    Performs a simple query to verify the database connection is working.
    
    Returns:
        ComponentHealth with database status
    
    Requirements: 22.7
    """
    start_time = time.time()
    
    if _prisma_client is None:
        return ComponentHealth(
            name="database",
            status=HealthStatus.UNHEALTHY,
            message="Database client not configured",
            last_check=datetime.utcnow(),
        )
    
    try:
        # Perform a simple query to check connectivity
        # Using raw query to minimize overhead
        await _prisma_client.db.execute_raw("SELECT 1")
        
        latency_ms = (time.time() - start_time) * 1000
        
        # Determine status based on latency
        if latency_ms > 1000:  # > 1 second is degraded
            status = HealthStatus.DEGRADED
            message = f"High latency: {latency_ms:.1f}ms"
        else:
            status = HealthStatus.HEALTHY
            message = "Connection active"
        
        return ComponentHealth(
            name="database",
            status=status,
            message=message,
            latency_ms=latency_ms,
            last_check=datetime.utcnow(),
        )
    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        logger.error(f"Database health check failed: {e}")
        return ComponentHealth(
            name="database",
            status=HealthStatus.UNHEALTHY,
            message=f"Connection failed: {str(e)[:100]}",
            latency_ms=latency_ms,
            last_check=datetime.utcnow(),
        )


async def check_redis_health() -> ComponentHealth:
    """
    Check Redis connectivity.
    
    Performs a PING command to verify the Redis connection is working.
    
    Returns:
        ComponentHealth with Redis status
    
    Requirements: 22.7
    """
    start_time = time.time()
    
    if _redis_client is None:
        return ComponentHealth(
            name="redis",
            status=HealthStatus.UNHEALTHY,
            message="Redis client not configured",
            last_check=datetime.utcnow(),
        )
    
    try:
        # Perform a PING to check connectivity
        result = await _redis_client.ping()
        
        latency_ms = (time.time() - start_time) * 1000
        
        if not result:
            return ComponentHealth(
                name="redis",
                status=HealthStatus.UNHEALTHY,
                message="PING returned False",
                latency_ms=latency_ms,
                last_check=datetime.utcnow(),
            )
        
        # Determine status based on latency
        if latency_ms > 100:  # > 100ms is degraded for Redis
            status = HealthStatus.DEGRADED
            message = f"High latency: {latency_ms:.1f}ms"
        else:
            status = HealthStatus.HEALTHY
            message = "Connection active"
        
        return ComponentHealth(
            name="redis",
            status=status,
            message=message,
            latency_ms=latency_ms,
            last_check=datetime.utcnow(),
        )
    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        logger.error(f"Redis health check failed: {e}")
        return ComponentHealth(
            name="redis",
            status=HealthStatus.UNHEALTHY,
            message=f"Connection failed: {str(e)[:100]}",
            latency_ms=latency_ms,
            last_check=datetime.utcnow(),
        )


async def check_external_service_health(
    name: str,
    check_func: Callable[[], Any],
) -> ComponentHealth:
    """
    Check external service health using provided check function.
    
    Args:
        name: Service name
        check_func: Async callable that raises on failure
    
    Returns:
        ComponentHealth with service status
    
    Requirements: 22.7
    """
    start_time = time.time()
    
    try:
        # Execute the health check function
        if asyncio.iscoroutinefunction(check_func):
            await check_func()
        else:
            check_func()
        
        latency_ms = (time.time() - start_time) * 1000
        
        return ComponentHealth(
            name=name,
            status=HealthStatus.HEALTHY,
            message="Service available",
            latency_ms=latency_ms,
            last_check=datetime.utcnow(),
        )
    except Exception as e:
        latency_ms = (time.time() - start_time) * 1000
        logger.error(f"External service '{name}' health check failed: {e}")
        return ComponentHealth(
            name=name,
            status=HealthStatus.UNHEALTHY,
            message=f"Service unavailable: {str(e)[:100]}",
            latency_ms=latency_ms,
            last_check=datetime.utcnow(),
        )


def determine_overall_status(components: List[ComponentHealth]) -> HealthStatus:
    """
    Determine overall health status from component statuses.
    
    Rules:
    - If any component is UNHEALTHY, overall is UNHEALTHY
    - If any component is DEGRADED, overall is DEGRADED
    - Otherwise, overall is HEALTHY
    
    Args:
        components: List of component health statuses
    
    Returns:
        Overall health status
    """
    if not components:
        return HealthStatus.HEALTHY
    
    has_unhealthy = any(c.status == HealthStatus.UNHEALTHY for c in components)
    has_degraded = any(c.status == HealthStatus.DEGRADED for c in components)
    
    if has_unhealthy:
        return HealthStatus.UNHEALTHY
    elif has_degraded:
        return HealthStatus.DEGRADED
    else:
        return HealthStatus.HEALTHY


@router.get(
    "",
    response_model=HealthCheckResponse,
    summary="Health Check",
    description="Check the health of the enterprise module and its dependencies.",
)
async def health_check(
    include_details: bool = True,
) -> HealthCheckResponse:
    """
    Health check endpoint for the enterprise module.
    
    Checks connectivity to:
    - Database (PostgreSQL via Prisma)
    - Redis (for rate limiting)
    - External services (secret managers, etc.)
    
    Args:
        include_details: Whether to include component details
    
    Returns:
        HealthCheckResponse with overall and component status
    
    Requirements: 22.7
    """
    components: List[ComponentHealth] = []
    
    # Check database
    db_health = await check_database_health()
    components.append(db_health)
    
    # Check Redis
    redis_health = await check_redis_health()
    components.append(redis_health)
    
    # Check external services
    for service_name, check_func in _external_services.items():
        service_health = await check_external_service_health(
            service_name, check_func
        )
        components.append(service_health)
    
    # Determine overall status
    overall_status = determine_overall_status(components)
    
    return HealthCheckResponse(
        status=overall_status,
        version=__version__,
        timestamp=datetime.utcnow(),
        components=components if include_details else [],
    )


@router.get(
    "/liveness",
    summary="Liveness Probe",
    description="Simple liveness check for Kubernetes probes.",
)
async def liveness_probe() -> Dict[str, str]:
    """
    Simple liveness probe endpoint.
    
    This endpoint always returns 200 OK if the service is running.
    Used for Kubernetes liveness probes.
    
    Returns:
        Simple status dict
    """
    return {"status": "alive"}


@router.get(
    "/readiness",
    summary="Readiness Probe",
    description="Readiness check for Kubernetes probes.",
)
async def readiness_probe() -> Dict[str, Any]:
    """
    Readiness probe endpoint.
    
    Checks if the service is ready to accept traffic by verifying
    critical dependencies (database).
    
    Returns:
        Status dict with readiness information
    
    Raises:
        HTTPException: If service is not ready
    """
    # Check database connectivity (required for readiness)
    db_health = await check_database_health()
    
    if db_health.status == HealthStatus.UNHEALTHY:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "not_ready",
                "reason": "Database unavailable",
                "message": db_health.message,
            },
        )
    
    return {
        "status": "ready",
        "database": db_health.status.value,
    }


@router.get(
    "/database",
    response_model=ComponentHealth,
    summary="Database Health",
    description="Check database connectivity.",
)
async def database_health() -> ComponentHealth:
    """
    Check database health specifically.
    
    Returns:
        ComponentHealth with database status
    
    Requirements: 22.7
    """
    return await check_database_health()


@router.get(
    "/redis",
    response_model=ComponentHealth,
    summary="Redis Health",
    description="Check Redis connectivity.",
)
async def redis_health() -> ComponentHealth:
    """
    Check Redis health specifically.
    
    Returns:
        ComponentHealth with Redis status
    
    Requirements: 22.7
    """
    return await check_redis_health()


def register_external_service(
    name: str,
    check_func: Callable[[], Any],
) -> None:
    """
    Register an external service for health checking.
    
    Args:
        name: Service name
        check_func: Async callable that raises on failure
    
    Example:
        ```python
        async def check_vault():
            await vault_client.health()
        
        register_external_service("vault", check_vault)
        ```
    """
    global _external_services
    _external_services[name] = check_func
    logger.info(f"Registered external service for health check: {name}")


def unregister_external_service(name: str) -> None:
    """
    Unregister an external service from health checking.
    
    Args:
        name: Service name to unregister
    """
    global _external_services
    if name in _external_services:
        del _external_services[name]
        logger.info(f"Unregistered external service from health check: {name}")


__all__ = [
    "router",
    "init_health_handlers",
    "check_database_health",
    "check_redis_health",
    "check_external_service_health",
    "determine_overall_status",
    "register_external_service",
    "unregister_external_service",
]
