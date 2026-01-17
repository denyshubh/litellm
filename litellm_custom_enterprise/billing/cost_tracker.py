"""
Cost Tracker

Tracks usage costs at multiple entity levels (organization, team, user, key)
and provides cost aggregation for reporting.

Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6
"""

import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from litellm_custom_enterprise.types.billing import CostRecord, DailySpendSummary

# Configure logging
logger = logging.getLogger(__name__)


class CostTracker:
    """
    Tracks usage costs at multiple entity levels.
    
    This class extends LiteLLM's CustomLogger to track costs for each
    API request with attribution to organization, team, user, and API key.
    
    Requirements: 8.1, 8.3, 8.5, 8.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        audit_logger: Optional audit logger for recording operations
    """
    
    def __init__(
        self,
        prisma_client: Any,
        audit_logger: Optional[Any] = None
    ):
        """
        Initialize the CostTracker.
        
        Args:
            prisma_client: The Prisma client for database operations.
            audit_logger: Optional audit logger for recording operations.
        """
        self.prisma_client = prisma_client
        self.audit_logger = audit_logger
    
    async def async_log_success_event(
        self,
        kwargs: Dict[str, Any],
        response_obj: Any,
        start_time: datetime,
        end_time: datetime
    ) -> None:
        """
        Log successful request with cost attribution.
        
        This method is called by LiteLLM after each successful API request.
        It calculates the cost and records it at each entity level.
        
        Requirements: 8.1, 8.3, 8.5, 8.6
        
        Args:
            kwargs: Request kwargs containing model, messages, etc.
            response_obj: The response from the LLM provider.
            start_time: When the request started.
            end_time: When the request completed.
        """
        try:
            # Extract cost from response
            cost = self._calculate_cost(kwargs, response_obj)
            
            # Extract entity IDs from kwargs
            litellm_params = kwargs.get("litellm_params", {})
            metadata = litellm_params.get("metadata", {})
            
            organization_id = (
                metadata.get("organization_id") or
                litellm_params.get("organization_id") or
                kwargs.get("organization_id")
            )
            team_id = (
                metadata.get("team_id") or
                litellm_params.get("team_id") or
                kwargs.get("team_id")
            )
            user_id = (
                metadata.get("user_id") or
                litellm_params.get("user_id") or
                kwargs.get("user")
            )
            api_key = litellm_params.get("api_key")
            
            # Extract token counts
            tokens = self._extract_tokens(response_obj)
            
            # Get model and provider
            model = kwargs.get("model", "unknown")
            
            # Record cost at each level
            await self._record_cost(
                organization_id=organization_id,
                team_id=team_id,
                user_id=user_id,
                api_key=api_key,
                cost=cost,
                model=model,
                tokens=tokens,
                timestamp=end_time
            )
            
            logger.debug(
                f"Recorded cost ${cost:.6f} for org={organization_id}, "
                f"team={team_id}, user={user_id}, model={model}"
            )
            
        except Exception as e:
            logger.exception(f"Failed to log cost: {e}")
    
    def _calculate_cost(
        self,
        kwargs: Dict[str, Any],
        response_obj: Any
    ) -> float:
        """
        Calculate cost based on token usage and model pricing.
        
        Requirements: 8.5
        
        Args:
            kwargs: Request kwargs.
            response_obj: The response from the LLM provider.
        
        Returns:
            The calculated cost in USD.
        """
        # Try to get cost from response (LiteLLM often includes this)
        if hasattr(response_obj, "_hidden_params"):
            hidden = response_obj._hidden_params
            if isinstance(hidden, dict) and "response_cost" in hidden:
                return float(hidden["response_cost"])
        
        # Try to get from response usage
        usage = getattr(response_obj, "usage", None)
        if usage is None and hasattr(response_obj, "model_dump"):
            data = response_obj.model_dump()
            usage = data.get("usage")
        
        if usage:
            # Use LiteLLM's cost calculation if available
            try:
                import litellm
                model = kwargs.get("model", "")
                prompt_tokens = getattr(usage, "prompt_tokens", 0) or usage.get("prompt_tokens", 0)
                completion_tokens = getattr(usage, "completion_tokens", 0) or usage.get("completion_tokens", 0)
                
                cost = litellm.completion_cost(
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens
                )
                return float(cost) if cost else 0.0
            except Exception:
                pass
        
        return 0.0
    
    def _extract_tokens(self, response_obj: Any) -> Dict[str, int]:
        """
        Extract token counts from response.
        
        Args:
            response_obj: The response from the LLM provider.
        
        Returns:
            Dict with prompt_tokens, completion_tokens, total_tokens.
        """
        tokens = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0
        }
        
        usage = getattr(response_obj, "usage", None)
        if usage is None and hasattr(response_obj, "model_dump"):
            data = response_obj.model_dump()
            usage = data.get("usage")
        
        if usage:
            if hasattr(usage, "prompt_tokens"):
                tokens["prompt_tokens"] = usage.prompt_tokens or 0
                tokens["completion_tokens"] = usage.completion_tokens or 0
                tokens["total_tokens"] = usage.total_tokens or 0
            elif isinstance(usage, dict):
                tokens["prompt_tokens"] = usage.get("prompt_tokens", 0)
                tokens["completion_tokens"] = usage.get("completion_tokens", 0)
                tokens["total_tokens"] = usage.get("total_tokens", 0)
        
        return tokens
    
    async def _record_cost(
        self,
        organization_id: Optional[str],
        team_id: Optional[str],
        user_id: Optional[str],
        api_key: Optional[str],
        cost: float,
        model: str,
        tokens: Dict[str, int],
        timestamp: datetime
    ) -> None:
        """
        Record cost to daily spend tables.
        
        Requirements: 8.6
        
        Args:
            organization_id: Organization ID.
            team_id: Team ID.
            user_id: User ID.
            api_key: API key (hashed).
            cost: Cost in USD.
            model: Model name.
            tokens: Token counts.
            timestamp: Request timestamp.
        """
        date_str = timestamp.strftime("%Y-%m-%d")
        
        # Update organization daily spend
        if organization_id:
            await self._upsert_daily_spend(
                table="litellm_dailyorganizationspend",
                entity_field="organization_id",
                entity_id=organization_id,
                date=date_str,
                cost=cost,
                tokens=tokens,
                model=model,
                api_key=api_key
            )
        
        # Update team daily spend
        if team_id:
            await self._upsert_daily_spend(
                table="litellm_dailyteamspend",
                entity_field="team_id",
                entity_id=team_id,
                date=date_str,
                cost=cost,
                tokens=tokens,
                model=model,
                api_key=api_key
            )
        
        # Update user daily spend (using LiteLLM_SpendLogs or similar)
        if user_id:
            await self._upsert_user_spend(
                user_id=user_id,
                date=date_str,
                cost=cost,
                tokens=tokens,
                model=model
            )
    
    async def _upsert_daily_spend(
        self,
        table: str,
        entity_field: str,
        entity_id: str,
        date: str,
        cost: float,
        tokens: Dict[str, int],
        model: str,
        api_key: Optional[str]
    ) -> None:
        """Upsert daily spend record."""
        try:
            # Get the table accessor
            table_accessor = getattr(self.prisma_client.db, table, None)
            if table_accessor is None:
                logger.warning(f"Table {table} not found")
                return
            
            # Try to find existing record
            existing = await table_accessor.find_first(
                where={
                    entity_field: entity_id,
                    "date": date
                }
            )
            
            if existing:
                # Update existing record
                await table_accessor.update(
                    where={"id": existing.id},
                    data={
                        "spend": {"increment": cost},
                        "total_tokens": {"increment": tokens["total_tokens"]},
                        "prompt_tokens": {"increment": tokens["prompt_tokens"]},
                        "completion_tokens": {"increment": tokens["completion_tokens"]},
                        "request_count": {"increment": 1}
                    }
                )
            else:
                # Create new record
                await table_accessor.create(
                    data={
                        entity_field: entity_id,
                        "date": date,
                        "spend": cost,
                        "total_tokens": tokens["total_tokens"],
                        "prompt_tokens": tokens["prompt_tokens"],
                        "completion_tokens": tokens["completion_tokens"],
                        "request_count": 1,
                        "model": model,
                        "api_key": api_key[:8] + "..." if api_key else None
                    }
                )
                
        except Exception as e:
            logger.warning(f"Failed to upsert daily spend for {table}: {e}")
    
    async def _upsert_user_spend(
        self,
        user_id: str,
        date: str,
        cost: float,
        tokens: Dict[str, int],
        model: str
    ) -> None:
        """Update user spend tracking."""
        try:
            # Update user's total spend in LiteLLM_UserTable
            await self.prisma_client.db.litellm_usertable.update_many(
                where={"user_id": user_id},
                data={"spend": {"increment": cost}}
            )
        except Exception as e:
            logger.warning(f"Failed to update user spend: {e}")


class CostAggregator:
    """
    Aggregates cost data for reporting.
    
    This class provides methods to query and aggregate cost data
    from the daily spend tables.
    
    Requirements: 8.2, 8.4
    
    Attributes:
        prisma_client: The Prisma client for database operations
    """
    
    def __init__(self, prisma_client: Any):
        """
        Initialize the CostAggregator.
        
        Args:
            prisma_client: The Prisma client for database operations.
        """
        self.prisma_client = prisma_client
    
    async def get_organization_costs(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        group_by: str = "day"
    ) -> List[Dict[str, Any]]:
        """
        Get aggregated costs for organization.
        
        Requirements: 8.2
        
        Args:
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            group_by: Grouping period (day, week, month).
        
        Returns:
            List of cost records grouped by period.
        """
        try:
            records = await self.prisma_client.db.litellm_dailyorganizationspend.find_many(
                where={
                    "organization_id": organization_id,
                    "date": {
                        "gte": start_date,
                        "lte": end_date
                    }
                },
                order={"date": "asc"}
            )
            
            return self._group_records(records, group_by)
            
        except Exception as e:
            logger.exception(f"Failed to get organization costs: {e}")
            return []
    
    async def get_team_costs(
        self,
        team_id: str,
        start_date: str,
        end_date: str,
        group_by: str = "day"
    ) -> List[Dict[str, Any]]:
        """
        Get aggregated costs for team.
        
        Requirements: 8.2
        
        Args:
            team_id: The team ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            group_by: Grouping period (day, week, month).
        
        Returns:
            List of cost records grouped by period.
        """
        try:
            records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                where={
                    "team_id": team_id,
                    "date": {
                        "gte": start_date,
                        "lte": end_date
                    }
                },
                order={"date": "asc"}
            )
            
            return self._group_records(records, group_by)
            
        except Exception as e:
            logger.exception(f"Failed to get team costs: {e}")
            return []
    
    async def get_model_breakdown(
        self,
        organization_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """
        Get cost breakdown by model.
        
        Requirements: 8.4
        
        Args:
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
        
        Returns:
            List of cost records grouped by model.
        """
        try:
            records = await self.prisma_client.db.litellm_dailyorganizationspend.find_many(
                where={
                    "organization_id": organization_id,
                    "date": {
                        "gte": start_date,
                        "lte": end_date
                    }
                }
            )
            
            # Aggregate by model
            model_costs: Dict[str, Dict[str, Any]] = {}
            for record in records:
                model = getattr(record, "model", "unknown") or "unknown"
                if model not in model_costs:
                    model_costs[model] = {
                        "model": model,
                        "cost": 0.0,
                        "tokens": 0,
                        "requests": 0
                    }
                model_costs[model]["cost"] += float(record.spend or 0)
                model_costs[model]["tokens"] += int(record.total_tokens or 0)
                model_costs[model]["requests"] += int(record.request_count or 0)
            
            return list(model_costs.values())
            
        except Exception as e:
            logger.exception(f"Failed to get model breakdown: {e}")
            return []
    
    async def get_total_spend(
        self,
        entity_type: str,
        entity_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> float:
        """
        Get total spend for an entity.
        
        Args:
            entity_type: Type of entity (organization, team, user).
            entity_id: Entity ID.
            start_date: Optional start date filter.
            end_date: Optional end date filter.
        
        Returns:
            Total spend amount.
        """
        try:
            table_map = {
                "organization": "litellm_dailyorganizationspend",
                "team": "litellm_dailyteamspend"
            }
            
            table_name = table_map.get(entity_type)
            if not table_name:
                return 0.0
            
            table = getattr(self.prisma_client.db, table_name, None)
            if not table:
                return 0.0
            
            where: Dict[str, Any] = {
                f"{entity_type}_id": entity_id
            }
            
            if start_date or end_date:
                where["date"] = {}
                if start_date:
                    where["date"]["gte"] = start_date
                if end_date:
                    where["date"]["lte"] = end_date
            
            records = await table.find_many(where=where)
            
            return sum(float(r.spend or 0) for r in records)
            
        except Exception as e:
            logger.exception(f"Failed to get total spend: {e}")
            return 0.0
    
    def _group_records(
        self,
        records: List[Any],
        group_by: str
    ) -> List[Dict[str, Any]]:
        """Group records by time period."""
        if group_by == "day":
            # Already daily, just format
            return [
                {
                    "date": r.date,
                    "cost": float(r.spend or 0),
                    "tokens": int(r.total_tokens or 0),
                    "requests": int(r.request_count or 0)
                }
                for r in records
            ]
        
        # Group by week or month
        grouped: Dict[str, Dict[str, Any]] = {}
        
        for record in records:
            date = datetime.strptime(record.date, "%Y-%m-%d")
            
            if group_by == "week":
                # Get start of week (Monday)
                week_start = date - timedelta(days=date.weekday())
                key = week_start.strftime("%Y-%m-%d")
            else:  # month
                key = date.strftime("%Y-%m")
            
            if key not in grouped:
                grouped[key] = {
                    "date": key,
                    "cost": 0.0,
                    "tokens": 0,
                    "requests": 0
                }
            
            grouped[key]["cost"] += float(record.spend or 0)
            grouped[key]["tokens"] += int(record.total_tokens or 0)
            grouped[key]["requests"] += int(record.request_count or 0)
        
        return list(grouped.values())
