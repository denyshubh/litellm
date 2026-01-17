"""
Resilience Patterns Module

Provides circuit breaker and retry policy implementations for handling
external service failures gracefully.

Components:
- CircuitBreaker: Circuit breaker pattern for external service calls
- RetryPolicy: Configurable retry with exponential backoff and jitter

Requirements: 22.1, 22.2, 22.4, 22.5, 22.6
"""

import asyncio
import logging
import random
import time
from datetime import datetime, timedelta
from enum import Enum
from functools import wraps
from typing import (
    Any,
    Awaitable,
    Callable,
    Generic,
    Optional,
    Set,
    Tuple,
    Type,
    TypeVar,
    Union,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitState(str, Enum):
    """
    Circuit breaker states.
    
    - CLOSED: Normal operation, requests pass through
    - OPEN: Circuit is tripped, requests are rejected
    - HALF_OPEN: Testing recovery, limited requests allowed
    
    Requirements: 22.2
    """
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerError(Exception):
    """Exception raised when circuit breaker is open."""
    
    def __init__(self, message: str, state: CircuitState, retry_after: Optional[int] = None):
        super().__init__(message)
        self.state = state
        self.retry_after = retry_after


class CircuitBreaker(Generic[T]):
    """
    Circuit breaker for external service calls.
    
    Implements the circuit breaker pattern to prevent cascading failures
    when external services are unavailable. The circuit breaker has three states:
    
    - CLOSED: Normal operation, all requests pass through
    - OPEN: Service is failing, requests are rejected immediately
    - HALF_OPEN: Testing if service has recovered
    
    Attributes:
        failure_threshold: Number of failures before opening circuit
        recovery_timeout: Seconds to wait before attempting recovery
        half_open_max_calls: Number of test calls in half-open state
        success_threshold: Successes needed in half-open to close circuit
    
    Example:
        ```python
        breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=30)
        
        async def fetch_data():
            return await external_service.get_data()
        
        async def fallback():
            return cached_data
        
        result = await breaker.call(fetch_data, fallback=fallback)
        ```
    
    Requirements: 22.2
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 30,
        half_open_max_calls: int = 3,
        success_threshold: int = 2,
        name: str = "default",
    ):
        """
        Initialize the circuit breaker.
        
        Args:
            failure_threshold: Number of consecutive failures to open circuit
            recovery_timeout: Seconds to wait before testing recovery
            half_open_max_calls: Max calls allowed in half-open state
            success_threshold: Successes needed in half-open to close circuit
            name: Name for logging and identification
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.success_threshold = success_threshold
        self.name = name
        
        # State tracking
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[datetime] = None
        self._half_open_calls = 0
        
        # Lock for thread safety
        self._lock = asyncio.Lock()
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state."""
        return self._state
    
    @property
    def failure_count(self) -> int:
        """Get current failure count."""
        return self._failure_count
    
    @property
    def is_closed(self) -> bool:
        """Check if circuit is closed (normal operation)."""
        return self._state == CircuitState.CLOSED
    
    @property
    def is_open(self) -> bool:
        """Check if circuit is open (rejecting requests)."""
        return self._state == CircuitState.OPEN
    
    @property
    def is_half_open(self) -> bool:
        """Check if circuit is half-open (testing recovery)."""
        return self._state == CircuitState.HALF_OPEN
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt recovery."""
        if self._last_failure_time is None:
            return True
        elapsed = datetime.utcnow() - self._last_failure_time
        return elapsed > timedelta(seconds=self.recovery_timeout)
    
    def _on_success(self) -> None:
        """Handle successful call."""
        if self._state == CircuitState.HALF_OPEN:
            self._success_count += 1
            if self._success_count >= self.success_threshold:
                logger.info(
                    f"CircuitBreaker[{self.name}]: Closing circuit after "
                    f"{self._success_count} successful calls"
                )
                self._state = CircuitState.CLOSED
                self._failure_count = 0
                self._success_count = 0
                self._half_open_calls = 0
        elif self._state == CircuitState.CLOSED:
            # Reset failure count on success
            self._failure_count = 0
    
    def _on_failure(self, error: Exception) -> None:
        """Handle failed call."""
        self._failure_count += 1
        self._last_failure_time = datetime.utcnow()
        
        if self._state == CircuitState.HALF_OPEN:
            logger.warning(
                f"CircuitBreaker[{self.name}]: Failure in half-open state, "
                f"reopening circuit: {error}"
            )
            self._state = CircuitState.OPEN
            self._success_count = 0
            self._half_open_calls = 0
        elif self._state == CircuitState.CLOSED:
            if self._failure_count >= self.failure_threshold:
                logger.warning(
                    f"CircuitBreaker[{self.name}]: Opening circuit after "
                    f"{self._failure_count} failures"
                )
                self._state = CircuitState.OPEN
    
    async def call(
        self,
        func: Callable[..., Awaitable[T]],
        *args: Any,
        fallback: Optional[Callable[..., Awaitable[T]]] = None,
        **kwargs: Any,
    ) -> T:
        """
        Execute function with circuit breaker protection.
        
        Args:
            func: Async function to execute
            *args: Positional arguments for func
            fallback: Optional fallback function if circuit is open
            **kwargs: Keyword arguments for func
        
        Returns:
            Result from func or fallback
        
        Raises:
            CircuitBreakerError: If circuit is open and no fallback provided
        
        Requirements: 22.2, 22.4
        """
        async with self._lock:
            # Check if we should transition from OPEN to HALF_OPEN
            if self._state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    logger.info(
                        f"CircuitBreaker[{self.name}]: Transitioning to half-open state"
                    )
                    self._state = CircuitState.HALF_OPEN
                    self._half_open_calls = 0
                    self._success_count = 0
                else:
                    # Circuit is open, use fallback or raise error
                    retry_after = self.recovery_timeout
                    if self._last_failure_time:
                        elapsed = (datetime.utcnow() - self._last_failure_time).total_seconds()
                        retry_after = max(0, int(self.recovery_timeout - elapsed))
                    
                    if fallback:
                        logger.debug(
                            f"CircuitBreaker[{self.name}]: Using fallback (circuit open)"
                        )
                        return await fallback(*args, **kwargs)
                    
                    raise CircuitBreakerError(
                        f"Circuit breaker '{self.name}' is open",
                        state=self._state,
                        retry_after=retry_after,
                    )
            
            # Check half-open call limit
            if self._state == CircuitState.HALF_OPEN:
                if self._half_open_calls >= self.half_open_max_calls:
                    if fallback:
                        logger.debug(
                            f"CircuitBreaker[{self.name}]: Using fallback "
                            "(half-open call limit reached)"
                        )
                        return await fallback(*args, **kwargs)
                    raise CircuitBreakerError(
                        f"Circuit breaker '{self.name}' half-open call limit reached",
                        state=self._state,
                        retry_after=self.recovery_timeout,
                    )
                self._half_open_calls += 1
        
        # Execute the function
        try:
            result = await func(*args, **kwargs)
            async with self._lock:
                self._on_success()
            return result
        except Exception as e:
            async with self._lock:
                self._on_failure(e)
            
            # Log the error with context
            logger.error(
                f"CircuitBreaker[{self.name}]: Call failed: {e}",
                exc_info=True,
            )
            
            # Try fallback if available
            if fallback:
                logger.info(
                    f"CircuitBreaker[{self.name}]: Using fallback after failure"
                )
                return await fallback(*args, **kwargs)
            
            raise
    
    def reset(self) -> None:
        """Reset the circuit breaker to closed state."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time = None
        self._half_open_calls = 0
        logger.info(f"CircuitBreaker[{self.name}]: Reset to closed state")
    
    def get_status(self) -> dict:
        """Get current circuit breaker status."""
        return {
            "name": self.name,
            "state": self._state.value,
            "failure_count": self._failure_count,
            "success_count": self._success_count,
            "last_failure_time": (
                self._last_failure_time.isoformat()
                if self._last_failure_time
                else None
            ),
            "half_open_calls": self._half_open_calls,
            "failure_threshold": self.failure_threshold,
            "recovery_timeout": self.recovery_timeout,
        }


class RetryPolicy:
    """
    Configurable retry policy with exponential backoff and jitter.
    
    Implements retry logic for transient failures with:
    - Exponential backoff between retries
    - Random jitter to prevent thundering herd
    - Configurable retry exceptions
    - Maximum retry attempts
    
    Example:
        ```python
        policy = RetryPolicy(
            max_retries=3,
            base_delay=1.0,
            max_delay=30.0,
            exponential_base=2.0,
            jitter=0.1,
            retry_exceptions=(ConnectionError, TimeoutError),
        )
        
        @policy.retry
        async def fetch_data():
            return await external_service.get_data()
        
        # Or use directly
        result = await policy.execute(fetch_data)
        ```
    
    Requirements: 22.6
    """
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0,
        jitter: float = 0.1,
        retry_exceptions: Optional[Tuple[Type[Exception], ...]] = None,
        name: str = "default",
    ):
        """
        Initialize the retry policy.
        
        Args:
            max_retries: Maximum number of retry attempts
            base_delay: Initial delay between retries (seconds)
            max_delay: Maximum delay between retries (seconds)
            exponential_base: Base for exponential backoff calculation
            jitter: Random jitter factor (0.0 to 1.0)
            retry_exceptions: Tuple of exception types to retry on
            name: Name for logging and identification
        """
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
        self.retry_exceptions = retry_exceptions or (Exception,)
        self.name = name
    
    def _calculate_delay(self, attempt: int) -> float:
        """
        Calculate delay for the given attempt with exponential backoff and jitter.
        
        Args:
            attempt: Current attempt number (0-indexed)
        
        Returns:
            Delay in seconds
        """
        # Exponential backoff
        delay = self.base_delay * (self.exponential_base ** attempt)
        
        # Cap at max delay
        delay = min(delay, self.max_delay)
        
        # Add jitter
        if self.jitter > 0:
            jitter_range = delay * self.jitter
            delay = delay + random.uniform(-jitter_range, jitter_range)
        
        return max(0, delay)
    
    def _should_retry(self, exception: Exception) -> bool:
        """Check if the exception should trigger a retry."""
        return isinstance(exception, self.retry_exceptions)
    
    async def execute(
        self,
        func: Callable[..., Awaitable[T]],
        *args: Any,
        **kwargs: Any,
    ) -> T:
        """
        Execute function with retry policy.
        
        Args:
            func: Async function to execute
            *args: Positional arguments for func
            **kwargs: Keyword arguments for func
        
        Returns:
            Result from func
        
        Raises:
            Exception: The last exception if all retries fail
        
        Requirements: 22.6
        """
        last_exception: Optional[Exception] = None
        
        for attempt in range(self.max_retries + 1):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                last_exception = e
                
                # Check if we should retry this exception
                if not self._should_retry(e):
                    logger.debug(
                        f"RetryPolicy[{self.name}]: Not retrying exception "
                        f"type {type(e).__name__}"
                    )
                    raise
                
                # Check if we have retries left
                if attempt >= self.max_retries:
                    logger.warning(
                        f"RetryPolicy[{self.name}]: All {self.max_retries} "
                        f"retries exhausted: {e}"
                    )
                    raise
                
                # Calculate delay and wait
                delay = self._calculate_delay(attempt)
                logger.info(
                    f"RetryPolicy[{self.name}]: Attempt {attempt + 1} failed, "
                    f"retrying in {delay:.2f}s: {e}"
                )
                await asyncio.sleep(delay)
        
        # This should never be reached, but just in case
        if last_exception:
            raise last_exception
        raise RuntimeError("Unexpected state in retry policy")
    
    def retry(
        self,
        func: Callable[..., Awaitable[T]],
    ) -> Callable[..., Awaitable[T]]:
        """
        Decorator to apply retry policy to an async function.
        
        Args:
            func: Async function to wrap
        
        Returns:
            Wrapped function with retry logic
        
        Example:
            ```python
            policy = RetryPolicy(max_retries=3)
            
            @policy.retry
            async def fetch_data():
                return await external_service.get_data()
            ```
        """
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> T:
            return await self.execute(func, *args, **kwargs)
        return wrapper


class ResilientService:
    """
    Combines circuit breaker and retry policy for resilient service calls.
    
    This class provides a convenient way to wrap external service calls
    with both retry logic and circuit breaker protection.
    
    Example:
        ```python
        service = ResilientService(
            name="redis",
            circuit_breaker=CircuitBreaker(failure_threshold=5),
            retry_policy=RetryPolicy(max_retries=3),
        )
        
        result = await service.call(
            redis_client.get,
            "key",
            fallback=lambda k: None,
        )
        ```
    
    Requirements: 22.1, 22.2, 22.4, 22.5, 22.6
    """
    
    def __init__(
        self,
        name: str,
        circuit_breaker: Optional[CircuitBreaker] = None,
        retry_policy: Optional[RetryPolicy] = None,
    ):
        """
        Initialize the resilient service.
        
        Args:
            name: Service name for logging
            circuit_breaker: Optional circuit breaker instance
            retry_policy: Optional retry policy instance
        """
        self.name = name
        self.circuit_breaker = circuit_breaker or CircuitBreaker(name=name)
        self.retry_policy = retry_policy or RetryPolicy(name=name)
    
    async def call(
        self,
        func: Callable[..., Awaitable[T]],
        *args: Any,
        fallback: Optional[Callable[..., Awaitable[T]]] = None,
        **kwargs: Any,
    ) -> T:
        """
        Execute function with retry and circuit breaker protection.
        
        The retry policy is applied first, then the circuit breaker.
        This means retries happen within the circuit breaker's protection.
        
        Args:
            func: Async function to execute
            *args: Positional arguments for func
            fallback: Optional fallback function
            **kwargs: Keyword arguments for func
        
        Returns:
            Result from func or fallback
        
        Requirements: 22.1, 22.2, 22.4, 22.5, 22.6
        """
        async def with_retry(*a: Any, **kw: Any) -> T:
            return await self.retry_policy.execute(func, *a, **kw)
        
        return await self.circuit_breaker.call(
            with_retry,
            *args,
            fallback=fallback,
            **kwargs,
        )
    
    def get_status(self) -> dict:
        """Get current service status."""
        return {
            "name": self.name,
            "circuit_breaker": self.circuit_breaker.get_status(),
            "retry_policy": {
                "max_retries": self.retry_policy.max_retries,
                "base_delay": self.retry_policy.base_delay,
                "max_delay": self.retry_policy.max_delay,
            },
        }


# Pre-configured resilient services for common external dependencies
_services: dict[str, ResilientService] = {}


def get_resilient_service(
    name: str,
    circuit_breaker: Optional[CircuitBreaker] = None,
    retry_policy: Optional[RetryPolicy] = None,
) -> ResilientService:
    """
    Get or create a resilient service by name.
    
    This function provides a singleton-like pattern for resilient services,
    ensuring that the same circuit breaker state is shared across calls.
    
    Args:
        name: Service name
        circuit_breaker: Optional circuit breaker (used only on creation)
        retry_policy: Optional retry policy (used only on creation)
    
    Returns:
        ResilientService instance
    """
    if name not in _services:
        _services[name] = ResilientService(
            name=name,
            circuit_breaker=circuit_breaker,
            retry_policy=retry_policy,
        )
    return _services[name]


def reset_all_services() -> None:
    """Reset all resilient services (useful for testing)."""
    for service in _services.values():
        service.circuit_breaker.reset()


__all__ = [
    "CircuitState",
    "CircuitBreakerError",
    "CircuitBreaker",
    "RetryPolicy",
    "ResilientService",
    "get_resilient_service",
    "reset_all_services",
]
