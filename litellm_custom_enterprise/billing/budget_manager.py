"""
Budget Manager

Manages budget limits and enforcement at organization, team, user, and key levels.

Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6
"""

import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional, Tuple

from litellm_custom_enterprise.types.billing import (
    BudgetCheckResult,
    BudgetConfig,
    BudgetPeriod,
    BudgetStatus,
)

# Configure logging
logger = logging.getLogger(__name__)


class BudgetExceededError(Exception):
    """Raised when a hard budget limit is exceeded."""
    
    def __init__(
        self,
        message: str,
        entity_type: str,
        entity_id: str,
        current_spend: float,
        budget_limit: float
    ):
        self.message = message
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.current_spend = current_spend
        self.budget_limit = budget_limit
        super().__init__(message)


class BudgetManager:
    """
    Manages budget limits and enforcement.
    
    This class provides:
    - Budget checking at organization, team, user, and key levels
    - Soft limit detection and alerting
    - Hard limit enforcement
    - Budget period calculation and reset
    - Budget configuration CRUD
    
    Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        alert_callback: Optional callback for soft limit alerts
        cost_aggregator: Optional CostAggregator for spend queries
    """
    
    def __init__(
        self,
        prisma_client: Any,
        alert_callback: Optional[Callable] = None,
        cost_aggregator: Optional[Any] = None
    ):
        """
        Initialize the BudgetManager.
        
        Args:
            prisma_client: The Prisma client for database operations.
            alert_callback: Optional async callback for soft limit alerts.
                           Signature: async def callback(alert_type, entity_type, entity_id, **kwargs)
            cost_aggregator: Optional CostAggregator for spend queries.
        """
        self.prisma_client = prisma_client
        self.alert_callback = alert_callback
        self.cost_aggregator = cost_aggregator
        
        # Cache for budget configs to reduce DB queries
        self._budget_cache: Dict[str, Tuple[Any, float]] = {}
        self._cache_ttl: int = 60  # 1 minute
        
        # Track soft limit alerts to avoid spamming
        self._soft_limit_alerts: Dict[str, float] = {}
        self._alert_cooldown: int = 3600  # 1 hour
    
    async def check_budget(
        self,
        entity_type: str,
        entity_id: str
    ) -> BudgetCheckResult:
        """
        Check budget status for entity.
        
        Requirements: 9.1, 9.2, 9.3
        
        Args:
            entity_type: Type of entity (organization, team, user, key).
            entity_id: The entity identifier.
        
        Returns:
            BudgetCheckResult with status, spend, and limits.
        """
        # Get budget configuration
        budget_config = await self._get_budget_config(entity_type, entity_id)
        
        if budget_config is None:
            return BudgetCheckResult(
                status=BudgetStatus.OK,
                current_spend=0.0,
                budget_limit=float("inf"),
                remaining=float("inf"),
                reset_at=None
            )
        
        # Get current spend for budget period
        current_spend = await self._get_current_spend(
            entity_type, entity_id, budget_config
        )
        
        # Get limits
        max_budget = getattr(budget_config, "max_budget", None)
        soft_budget = getattr(budget_config, "soft_budget", None)
        budget_reset_at = getattr(budget_config, "budget_reset_at", None)
        
        # Determine status
        if max_budget and current_spend >= max_budget:
            status = BudgetStatus.HARD_LIMIT_REACHED
        elif soft_budget and current_spend >= soft_budget:
            status = BudgetStatus.SOFT_LIMIT_REACHED
        else:
            status = BudgetStatus.OK
        
        budget_limit = max_budget if max_budget else float("inf")
        remaining = max(0.0, budget_limit - current_spend) if max_budget else float("inf")
        
        return BudgetCheckResult(
            status=status,
            current_spend=current_spend,
            budget_limit=budget_limit,
            remaining=remaining,
            reset_at=budget_reset_at
        )
    
    async def enforce_budget(
        self,
        entity_type: str,
        entity_id: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Enforce budget limit.
        
        Requirements: 9.3, 9.5, 9.6
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
        
        Returns:
            Tuple of (allowed, error_message).
            - allowed: True if request should proceed, False if blocked.
            - error_message: Error message if blocked, None otherwise.
        """
        result = await self.check_budget(entity_type, entity_id)
        
        if result.status == BudgetStatus.HARD_LIMIT_REACHED:
            # Block request (Requirement 9.6)
            return False, (
                f"Budget limit exceeded for {entity_type}. "
                f"Limit: ${result.budget_limit:.2f}, Spent: ${result.current_spend:.2f}"
            )
        
        if result.status == BudgetStatus.SOFT_LIMIT_REACHED:
            # Send alert but allow request (Requirement 9.5)
            await self._send_soft_limit_alert(entity_type, entity_id, result)
        
        return True, None
    
    async def set_budget(
        self,
        entity_type: str,
        entity_id: str,
        max_budget: Optional[float] = None,
        soft_budget: Optional[float] = None,
        budget_duration: Optional[str] = None,
        updated_by: str = "system"
    ) -> None:
        """
        Set budget configuration for entity.
        
        Requirements: 9.1, 9.4
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
            max_budget: Hard budget limit.
            soft_budget: Soft budget limit for alerts.
            budget_duration: Budget period (daily, weekly, monthly).
            updated_by: User making the change.
        """
        try:
            # Get the appropriate table based on entity type
            budget_id = await self._get_or_create_budget_id(entity_type, entity_id)
            
            if budget_id:
                # Update budget table
                update_data: Dict[str, Any] = {"updated_by": updated_by}
                
                if max_budget is not None:
                    update_data["max_budget"] = max_budget
                if soft_budget is not None:
                    update_data["soft_budget"] = soft_budget
                if budget_duration is not None:
                    update_data["budget_duration"] = budget_duration
                    # Calculate next reset time
                    update_data["budget_reset_at"] = self._calculate_next_reset(
                        budget_duration
                    )
                
                await self.prisma_client.db.litellm_budgettable.update(
                    where={"budget_id": budget_id},
                    data=update_data
                )
                
                # Invalidate cache
                cache_key = f"{entity_type}:{entity_id}"
                self._budget_cache.pop(cache_key, None)
                
                logger.info(
                    f"Updated budget for {entity_type} {entity_id}: "
                    f"max={max_budget}, soft={soft_budget}, duration={budget_duration}"
                )
                
        except Exception as e:
            logger.exception(f"Failed to set budget: {e}")
            raise
    
    async def get_budget_config(
        self,
        entity_type: str,
        entity_id: str
    ) -> Optional[BudgetConfig]:
        """
        Get budget configuration for entity.
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
        
        Returns:
            BudgetConfig if configured, None otherwise.
        """
        budget = await self._get_budget_config(entity_type, entity_id)
        
        if budget is None:
            return None
        
        return BudgetConfig(
            entity_type=entity_type,
            entity_id=entity_id,
            max_budget=getattr(budget, "max_budget", None),
            soft_budget=getattr(budget, "soft_budget", None),
            budget_period=self._parse_budget_period(
                getattr(budget, "budget_duration", None)
            ),
            budget_reset_at=getattr(budget, "budget_reset_at", None)
        )
    
    async def _get_budget_config(
        self,
        entity_type: str,
        entity_id: str
    ) -> Optional[Any]:
        """Get budget configuration from database with caching."""
        import time
        
        cache_key = f"{entity_type}:{entity_id}"
        
        # Check cache
        if cache_key in self._budget_cache:
            budget, cached_at = self._budget_cache[cache_key]
            if time.time() - cached_at < self._cache_ttl:
                return budget
        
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
                
            elif entity_type == "user":
                user = await self.prisma_client.db.litellm_usertable.find_first(
                    where={"user_id": entity_id}
                )
                budget_id = user.budget_id if user else None
                
            elif entity_type == "key":
                key = await self.prisma_client.db.litellm_verificationtoken.find_first(
                    where={"token": entity_id}
                )
                budget_id = key.budget_id if key else None
            
            if budget_id:
                budget = await self.prisma_client.db.litellm_budgettable.find_unique(
                    where={"budget_id": budget_id}
                )
                self._budget_cache[cache_key] = (budget, time.time())
                return budget
            
            return None
            
        except Exception as e:
            logger.warning(f"Failed to get budget config: {e}")
            return None
    
    async def _get_current_spend(
        self,
        entity_type: str,
        entity_id: str,
        budget_config: Any
    ) -> float:
        """
        Get current spend within budget period.
        
        Requirements: 9.4
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
            budget_config: The budget configuration.
        
        Returns:
            Current spend amount.
        """
        # Determine date range based on budget period
        budget_duration = getattr(budget_config, "budget_duration", None)
        budget_reset_at = getattr(budget_config, "budget_reset_at", None)
        
        start_date, end_date = self._get_budget_period_dates(
            budget_duration, budget_reset_at
        )
        
        # Use cost aggregator if available
        if self.cost_aggregator:
            return await self.cost_aggregator.get_total_spend(
                entity_type, entity_id, start_date, end_date
            )
        
        # Fallback: query directly
        try:
            if entity_type == "organization":
                org = await self.prisma_client.db.litellm_organizationtable.find_unique(
                    where={"organization_id": entity_id}
                )
                return float(org.spend or 0) if org else 0.0
                
            elif entity_type == "team":
                team = await self.prisma_client.db.litellm_teamtable.find_unique(
                    where={"team_id": entity_id}
                )
                return float(team.spend or 0) if team else 0.0
                
            elif entity_type == "user":
                user = await self.prisma_client.db.litellm_usertable.find_first(
                    where={"user_id": entity_id}
                )
                return float(user.spend or 0) if user else 0.0
                
            elif entity_type == "key":
                key = await self.prisma_client.db.litellm_verificationtoken.find_first(
                    where={"token": entity_id}
                )
                return float(key.spend or 0) if key else 0.0
            
            return 0.0
            
        except Exception as e:
            logger.warning(f"Failed to get current spend: {e}")
            return 0.0
    
    def _get_budget_period_dates(
        self,
        budget_duration: Optional[str],
        budget_reset_at: Optional[datetime]
    ) -> Tuple[Optional[str], Optional[str]]:
        """Calculate date range for budget period."""
        if not budget_duration:
            return None, None
        
        now = datetime.utcnow()
        end_date = now.strftime("%Y-%m-%d")
        
        if budget_duration == "daily":
            start_date = now.strftime("%Y-%m-%d")
        elif budget_duration == "weekly":
            # Start of current week (Monday)
            week_start = now - timedelta(days=now.weekday())
            start_date = week_start.strftime("%Y-%m-%d")
        elif budget_duration == "monthly":
            # Start of current month
            start_date = now.replace(day=1).strftime("%Y-%m-%d")
        else:
            # Use reset_at if available
            if budget_reset_at:
                # Calculate period start based on reset time
                start_date = budget_reset_at.strftime("%Y-%m-%d")
            else:
                return None, None
        
        return start_date, end_date
    
    def _calculate_next_reset(self, budget_duration: str) -> datetime:
        """Calculate next budget reset time."""
        now = datetime.utcnow()
        
        if budget_duration == "daily":
            # Next midnight UTC
            return (now + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        elif budget_duration == "weekly":
            # Next Monday midnight UTC
            days_until_monday = (7 - now.weekday()) % 7
            if days_until_monday == 0:
                days_until_monday = 7
            return (now + timedelta(days=days_until_monday)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        elif budget_duration == "monthly":
            # First of next month midnight UTC
            if now.month == 12:
                return now.replace(
                    year=now.year + 1, month=1, day=1,
                    hour=0, minute=0, second=0, microsecond=0
                )
            else:
                return now.replace(
                    month=now.month + 1, day=1,
                    hour=0, minute=0, second=0, microsecond=0
                )
        else:
            # Default to daily
            return (now + timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
    
    def _parse_budget_period(
        self,
        duration: Optional[str]
    ) -> Optional[BudgetPeriod]:
        """Parse budget duration string to BudgetPeriod enum."""
        if not duration:
            return None
        try:
            return BudgetPeriod(duration.lower())
        except ValueError:
            return None
    
    async def _get_or_create_budget_id(
        self,
        entity_type: str,
        entity_id: str
    ) -> Optional[str]:
        """Get or create budget ID for entity."""
        try:
            if entity_type == "organization":
                org = await self.prisma_client.db.litellm_organizationtable.find_unique(
                    where={"organization_id": entity_id}
                )
                if org and org.budget_id:
                    return org.budget_id
                # Create new budget
                import uuid
                budget_id = str(uuid.uuid4())
                await self.prisma_client.db.litellm_budgettable.create(
                    data={"budget_id": budget_id}
                )
                await self.prisma_client.db.litellm_organizationtable.update(
                    where={"organization_id": entity_id},
                    data={"budget_id": budget_id}
                )
                return budget_id
                
            elif entity_type == "team":
                team = await self.prisma_client.db.litellm_teamtable.find_unique(
                    where={"team_id": entity_id}
                )
                if team and team.budget_id:
                    return team.budget_id
                import uuid
                budget_id = str(uuid.uuid4())
                await self.prisma_client.db.litellm_budgettable.create(
                    data={"budget_id": budget_id}
                )
                await self.prisma_client.db.litellm_teamtable.update(
                    where={"team_id": entity_id},
                    data={"budget_id": budget_id}
                )
                return budget_id
            
            return None
            
        except Exception as e:
            logger.exception(f"Failed to get/create budget ID: {e}")
            return None
    
    async def _send_soft_limit_alert(
        self,
        entity_type: str,
        entity_id: str,
        result: BudgetCheckResult
    ) -> None:
        """
        Send alert when soft limit is reached.
        
        Requirements: 9.5
        
        Args:
            entity_type: Type of entity.
            entity_id: The entity identifier.
            result: The budget check result.
        """
        import time
        
        # Check cooldown to avoid alert spam
        alert_key = f"{entity_type}:{entity_id}"
        last_alert = self._soft_limit_alerts.get(alert_key, 0)
        
        if time.time() - last_alert < self._alert_cooldown:
            return
        
        self._soft_limit_alerts[alert_key] = time.time()
        
        if self.alert_callback:
            try:
                await self.alert_callback(
                    alert_type="budget_soft_limit",
                    entity_type=entity_type,
                    entity_id=entity_id,
                    current_spend=result.current_spend,
                    budget_limit=result.budget_limit,
                    remaining=result.remaining
                )
            except Exception as e:
                logger.warning(f"Failed to send soft limit alert: {e}")
        
        logger.warning(
            f"Soft budget limit reached for {entity_type} {entity_id}: "
            f"${result.current_spend:.2f} / ${result.budget_limit:.2f}"
        )
    
    def invalidate_cache(self, entity_type: Optional[str] = None, entity_id: Optional[str] = None) -> None:
        """Invalidate budget cache."""
        if entity_type and entity_id:
            cache_key = f"{entity_type}:{entity_id}"
            self._budget_cache.pop(cache_key, None)
        else:
            self._budget_cache.clear()
