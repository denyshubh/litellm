"""
Dashboard Metrics Service

Provides metrics aggregation and analytics for the dashboard API,
including usage summaries, time series data, model breakdowns,
team comparisons, and user leaderboards.

Requirements: 16.1, 16.2, 16.3, 16.4
"""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

# Configure logging
logger = logging.getLogger(__name__)


class MetricsService:
    """
    Service for dashboard metrics.
    
    This class provides methods to aggregate and query usage metrics
    for dashboard visualizations, including:
    - Usage summaries (total requests, tokens, costs, unique users)
    - Time series data for charts
    - Model usage breakdowns
    - Team comparisons
    - User leaderboards
    
    Requirements: 16.1, 16.2, 16.3, 16.4
    
    Attributes:
        prisma_client: The Prisma client for database operations
    """
    
    def __init__(self, prisma_client: Any):
        """
        Initialize the MetricsService.
        
        Args:
            prisma_client: The Prisma client for database operations.
        """
        self.prisma_client = prisma_client
    
    async def get_usage_summary(
        self,
        organization_id: str,
        team_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get usage summary metrics for dashboard cards.
        
        Returns aggregated metrics including total requests, tokens,
        cost, and unique users for the specified organization/team
        and date range.
        
        Requirements: 16.1
        
        Args:
            organization_id: The organization ID.
            team_id: Optional team ID to filter by.
            start_date: Start date (YYYY-MM-DD). Defaults to 30 days ago.
            end_date: End date (YYYY-MM-DD). Defaults to today.
        
        Returns:
            Dict with total_requests, total_tokens, total_cost, unique_users.
        """
        # Set default date range (last 30 days)
        if not end_date:
            end_date = datetime.utcnow().strftime("%Y-%m-%d")
        if not start_date:
            start_date = (datetime.utcnow() - timedelta(days=30)).strftime("%Y-%m-%d")
        
        try:
            total_requests = await self._count_requests(
                organization_id, team_id, start_date, end_date
            )
            total_tokens = await self._sum_tokens(
                organization_id, team_id, start_date, end_date
            )
            total_cost = await self._sum_cost(
                organization_id, team_id, start_date, end_date
            )
            unique_users = await self._count_unique_users(
                organization_id, team_id, start_date, end_date
            )
            
            return {
                "total_requests": total_requests,
                "total_tokens": total_tokens,
                "total_cost": round(total_cost, 2),
                "unique_users": unique_users,
                "period": {
                    "start_date": start_date,
                    "end_date": end_date
                }
            }
            
        except Exception as e:
            logger.exception(f"Failed to get usage summary: {e}")
            return {
                "total_requests": 0,
                "total_tokens": 0,
                "total_cost": 0.0,
                "unique_users": 0,
                "period": {
                    "start_date": start_date,
                    "end_date": end_date
                }
            }
    
    async def get_time_series(
        self,
        organization_id: str,
        metric: str,
        granularity: str,
        start_date: str,
        end_date: str,
        team_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get time series data for charts.
        
        Returns time series data for the specified metric with
        configurable granularity (hour, day, week).
        
        Requirements: 16.2
        
        Args:
            organization_id: The organization ID.
            metric: Metric type (requests, tokens, cost).
            granularity: Time granularity (hour, day, week).
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            team_id: Optional team ID to filter by.
        
        Returns:
            List of time series data points with timestamp and value.
        """
        try:
            # Get raw daily data
            if team_id:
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
            else:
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
            
            # Map metric to field
            metric_field_map = {
                "requests": "request_count",
                "tokens": "total_tokens",
                "cost": "spend"
            }
            field = metric_field_map.get(metric, "request_count")
            
            # Group by granularity
            return self._group_time_series(records, field, granularity)
            
        except Exception as e:
            logger.exception(f"Failed to get time series: {e}")
            return []
    
    async def get_model_breakdown(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        team_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get usage breakdown by model for pie charts.
        
        Returns usage statistics grouped by model, including
        cost, tokens, and request counts.
        
        Requirements: 16.4
        
        Args:
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            team_id: Optional team ID to filter by.
        
        Returns:
            List of model breakdown records.
        """
        try:
            if team_id:
                records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                    where={
                        "team_id": team_id,
                        "date": {
                            "gte": start_date,
                            "lte": end_date
                        }
                    }
                )
            else:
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
            model_stats: Dict[str, Dict[str, Any]] = {}
            for record in records:
                model = getattr(record, "model", "unknown") or "unknown"
                if model not in model_stats:
                    model_stats[model] = {
                        "model": model,
                        "cost": 0.0,
                        "tokens": 0,
                        "requests": 0,
                        "percentage": 0.0
                    }
                model_stats[model]["cost"] += float(record.spend or 0)
                model_stats[model]["tokens"] += int(record.total_tokens or 0)
                model_stats[model]["requests"] += int(record.request_count or 0)
            
            # Calculate percentages
            total_cost = sum(m["cost"] for m in model_stats.values())
            if total_cost > 0:
                for model in model_stats.values():
                    model["percentage"] = round((model["cost"] / total_cost) * 100, 2)
            
            # Sort by cost descending
            result = sorted(
                list(model_stats.values()),
                key=lambda x: x["cost"],
                reverse=True
            )
            
            return result
            
        except Exception as e:
            logger.exception(f"Failed to get model breakdown: {e}")
            return []
    
    async def get_team_comparison(
        self,
        organization_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """
        Get usage comparison across teams for bar charts.
        
        Returns usage statistics for all teams in the organization,
        allowing comparison of costs, tokens, and requests.
        
        Requirements: 16.3
        
        Args:
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
        
        Returns:
            List of team comparison records.
        """
        try:
            # Get all teams in organization
            teams = await self.prisma_client.db.litellm_teamtable.find_many(
                where={"organization_id": organization_id}
            )
            
            team_stats = []
            for team in teams:
                records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                    where={
                        "team_id": team.team_id,
                        "date": {
                            "gte": start_date,
                            "lte": end_date
                        }
                    }
                )
                
                total_cost = sum(float(r.spend or 0) for r in records)
                total_tokens = sum(int(r.total_tokens or 0) for r in records)
                total_requests = sum(int(r.request_count or 0) for r in records)
                
                team_stats.append({
                    "team_id": team.team_id,
                    "team_alias": getattr(team, "team_alias", None) or team.team_id,
                    "cost": round(total_cost, 2),
                    "tokens": total_tokens,
                    "requests": total_requests
                })
            
            # Sort by cost descending
            return sorted(team_stats, key=lambda x: x["cost"], reverse=True)
            
        except Exception as e:
            logger.exception(f"Failed to get team comparison: {e}")
            return []
    
    async def get_user_leaderboard(
        self,
        organization_id: str,
        team_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Get top users by usage.
        
        Returns a leaderboard of users ranked by their usage
        (cost, tokens, or requests).
        
        Requirements: 16.1
        
        Args:
            organization_id: The organization ID.
            team_id: Optional team ID to filter by.
            start_date: Start date (YYYY-MM-DD). Defaults to 30 days ago.
            end_date: End date (YYYY-MM-DD). Defaults to today.
            limit: Maximum number of users to return.
        
        Returns:
            List of user leaderboard entries.
        """
        # Set default date range
        if not end_date:
            end_date = datetime.utcnow().strftime("%Y-%m-%d")
        if not start_date:
            start_date = (datetime.utcnow() - timedelta(days=30)).strftime("%Y-%m-%d")
        
        try:
            # Query spend logs to get user-level data
            # This uses the LiteLLM_SpendLogs table which has user attribution
            where_clause: Dict[str, Any] = {
                "startTime": {
                    "gte": datetime.strptime(start_date, "%Y-%m-%d"),
                    "lte": datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
                }
            }
            
            # Add organization filter if we can determine it from team membership
            if team_id:
                where_clause["team_id"] = team_id
            
            # Try to get spend logs with user data
            try:
                records = await self.prisma_client.db.litellm_spendlogs.find_many(
                    where=where_clause,
                    take=10000  # Limit for performance
                )
            except Exception:
                # Table might not exist or have different schema
                logger.warning("Could not query spend logs for user leaderboard")
                return []
            
            # Aggregate by user
            user_stats: Dict[str, Dict[str, Any]] = {}
            for record in records:
                user_id = getattr(record, "user", None) or getattr(record, "end_user", None)
                if not user_id:
                    continue
                
                if user_id not in user_stats:
                    user_stats[user_id] = {
                        "user_id": user_id,
                        "cost": 0.0,
                        "tokens": 0,
                        "requests": 0
                    }
                
                user_stats[user_id]["cost"] += float(getattr(record, "spend", 0) or 0)
                user_stats[user_id]["tokens"] += int(getattr(record, "total_tokens", 0) or 0)
                user_stats[user_id]["requests"] += 1
            
            # Sort by cost and limit
            result = sorted(
                list(user_stats.values()),
                key=lambda x: x["cost"],
                reverse=True
            )[:limit]
            
            # Add rank
            for i, user in enumerate(result, 1):
                user["rank"] = i
                user["cost"] = round(user["cost"], 2)
            
            return result
            
        except Exception as e:
            logger.exception(f"Failed to get user leaderboard: {e}")
            return []
    
    # ========================================================================
    # Private Helper Methods
    # ========================================================================
    
    async def _count_requests(
        self,
        organization_id: str,
        team_id: Optional[str],
        start_date: str,
        end_date: str
    ) -> int:
        """Count total requests in date range."""
        try:
            if team_id:
                records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                    where={
                        "team_id": team_id,
                        "date": {"gte": start_date, "lte": end_date}
                    }
                )
            else:
                records = await self.prisma_client.db.litellm_dailyorganizationspend.find_many(
                    where={
                        "organization_id": organization_id,
                        "date": {"gte": start_date, "lte": end_date}
                    }
                )
            
            return sum(int(r.request_count or 0) for r in records)
            
        except Exception as e:
            logger.warning(f"Failed to count requests: {e}")
            return 0
    
    async def _sum_tokens(
        self,
        organization_id: str,
        team_id: Optional[str],
        start_date: str,
        end_date: str
    ) -> int:
        """Sum total tokens in date range."""
        try:
            if team_id:
                records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                    where={
                        "team_id": team_id,
                        "date": {"gte": start_date, "lte": end_date}
                    }
                )
            else:
                records = await self.prisma_client.db.litellm_dailyorganizationspend.find_many(
                    where={
                        "organization_id": organization_id,
                        "date": {"gte": start_date, "lte": end_date}
                    }
                )
            
            return sum(int(r.total_tokens or 0) for r in records)
            
        except Exception as e:
            logger.warning(f"Failed to sum tokens: {e}")
            return 0
    
    async def _sum_cost(
        self,
        organization_id: str,
        team_id: Optional[str],
        start_date: str,
        end_date: str
    ) -> float:
        """Sum total cost in date range."""
        try:
            if team_id:
                records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                    where={
                        "team_id": team_id,
                        "date": {"gte": start_date, "lte": end_date}
                    }
                )
            else:
                records = await self.prisma_client.db.litellm_dailyorganizationspend.find_many(
                    where={
                        "organization_id": organization_id,
                        "date": {"gte": start_date, "lte": end_date}
                    }
                )
            
            return sum(float(r.spend or 0) for r in records)
            
        except Exception as e:
            logger.warning(f"Failed to sum cost: {e}")
            return 0.0
    
    async def _count_unique_users(
        self,
        organization_id: str,
        team_id: Optional[str],
        start_date: str,
        end_date: str
    ) -> int:
        """Count unique users in date range."""
        try:
            # Try to get unique users from spend logs
            where_clause: Dict[str, Any] = {
                "startTime": {
                    "gte": datetime.strptime(start_date, "%Y-%m-%d"),
                    "lte": datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)
                }
            }
            
            if team_id:
                where_clause["team_id"] = team_id
            
            try:
                records = await self.prisma_client.db.litellm_spendlogs.find_many(
                    where=where_clause,
                    take=50000  # Limit for performance
                )
                
                unique_users = set()
                for record in records:
                    user_id = getattr(record, "user", None) or getattr(record, "end_user", None)
                    if user_id:
                        unique_users.add(user_id)
                
                return len(unique_users)
                
            except Exception:
                # Fallback: count team members
                if team_id:
                    members = await self.prisma_client.db.litellm_teammembership.find_many(
                        where={"team_id": team_id}
                    )
                    return len(members)
                else:
                    # Count users in organization's teams
                    teams = await self.prisma_client.db.litellm_teamtable.find_many(
                        where={"organization_id": organization_id}
                    )
                    unique_users = set()
                    for team in teams:
                        members = await self.prisma_client.db.litellm_teammembership.find_many(
                            where={"team_id": team.team_id}
                        )
                        for member in members:
                            unique_users.add(member.user_id)
                    return len(unique_users)
                    
        except Exception as e:
            logger.warning(f"Failed to count unique users: {e}")
            return 0
    
    def _group_time_series(
        self,
        records: List[Any],
        field: str,
        granularity: str
    ) -> List[Dict[str, Any]]:
        """Group records into time series by granularity."""
        if granularity == "day":
            # Already daily, just format
            return [
                {
                    "timestamp": r.date,
                    "value": float(getattr(r, field, 0) or 0) if field == "spend" 
                             else int(getattr(r, field, 0) or 0)
                }
                for r in records
            ]
        
        # Group by week or hour
        grouped: Dict[str, float] = {}
        
        for record in records:
            date = datetime.strptime(record.date, "%Y-%m-%d")
            
            if granularity == "week":
                # Get start of week (Monday)
                week_start = date - timedelta(days=date.weekday())
                key = week_start.strftime("%Y-%m-%d")
            elif granularity == "hour":
                # For hourly, we'd need more granular data
                # Fall back to daily for now
                key = record.date
            else:
                key = record.date
            
            if key not in grouped:
                grouped[key] = 0
            
            value = getattr(record, field, 0) or 0
            grouped[key] += float(value) if field == "spend" else int(value)
        
        # Convert to list and sort
        result = [
            {"timestamp": k, "value": round(v, 2) if field == "spend" else int(v)}
            for k, v in sorted(grouped.items())
        ]
        
        return result


class DataExporter:
    """
    Handles data export functionality for dashboard.
    
    Provides CSV and JSON export capabilities with streaming
    support for large datasets.
    
    Requirements: 16.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        metrics_service: MetricsService for data retrieval
    """
    
    def __init__(
        self,
        prisma_client: Any,
        metrics_service: Optional["MetricsService"] = None
    ):
        """
        Initialize the DataExporter.
        
        Args:
            prisma_client: The Prisma client for database operations.
            metrics_service: Optional MetricsService instance.
        """
        self.prisma_client = prisma_client
        self.metrics_service = metrics_service or MetricsService(prisma_client)
    
    async def export_usage_data(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        format: str = "csv",
        team_id: Optional[str] = None,
        include_models: bool = True,
        include_teams: bool = True
    ) -> str:
        """
        Export usage data in the specified format.
        
        Requirements: 16.6
        
        Args:
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            format: Export format ('csv' or 'json').
            team_id: Optional team ID to filter by.
            include_models: Include model breakdown.
            include_teams: Include team breakdown.
        
        Returns:
            Exported data as string (CSV or JSON).
        """
        # Gather all data
        data = await self._gather_export_data(
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            team_id=team_id,
            include_models=include_models,
            include_teams=include_teams
        )
        
        if format == "json":
            return self.generate_json(data)
        else:
            return self.generate_csv(data)
    
    async def _gather_export_data(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        team_id: Optional[str] = None,
        include_models: bool = True,
        include_teams: bool = True
    ) -> Dict[str, Any]:
        """Gather all data for export."""
        # Get summary
        summary = await self.metrics_service.get_usage_summary(
            organization_id=organization_id,
            team_id=team_id,
            start_date=start_date,
            end_date=end_date
        )
        
        # Get time series (daily)
        time_series = await self.metrics_service.get_time_series(
            organization_id=organization_id,
            metric="cost",
            granularity="day",
            start_date=start_date,
            end_date=end_date,
            team_id=team_id
        )
        
        # Get model breakdown
        model_breakdown = []
        if include_models:
            model_breakdown = await self.metrics_service.get_model_breakdown(
                organization_id=organization_id,
                start_date=start_date,
                end_date=end_date,
                team_id=team_id
            )
        
        # Get team comparison
        team_comparison = []
        if include_teams and not team_id:
            team_comparison = await self.metrics_service.get_team_comparison(
                organization_id=organization_id,
                start_date=start_date,
                end_date=end_date
            )
        
        return {
            "organization_id": organization_id,
            "team_id": team_id,
            "period": {
                "start_date": start_date,
                "end_date": end_date
            },
            "summary": summary,
            "daily_usage": time_series,
            "model_breakdown": model_breakdown,
            "team_comparison": team_comparison,
            "exported_at": datetime.utcnow().isoformat()
        }
    
    def generate_csv(self, data: Dict[str, Any]) -> str:
        """
        Generate CSV export from data.
        
        Requirements: 16.6
        
        Args:
            data: Export data dictionary.
        
        Returns:
            CSV formatted string.
        """
        import csv
        import io
        
        output = io.StringIO()
        
        # Write header section
        output.write("# Usage Data Export\n")
        output.write(f"Organization ID,{data.get('organization_id', '')}\n")
        if data.get("team_id"):
            output.write(f"Team ID,{data.get('team_id')}\n")
        period = data.get("period", {})
        output.write(f"Period,{period.get('start_date', '')} to {period.get('end_date', '')}\n")
        output.write(f"Exported At,{data.get('exported_at', '')}\n")
        output.write("\n")
        
        # Write summary section
        summary = data.get("summary", {})
        output.write("# Summary\n")
        output.write(f"Total Requests,{summary.get('total_requests', 0)}\n")
        output.write(f"Total Tokens,{summary.get('total_tokens', 0)}\n")
        output.write(f"Total Cost,${summary.get('total_cost', 0):.2f}\n")
        output.write(f"Unique Users,{summary.get('unique_users', 0)}\n")
        output.write("\n")
        
        # Write daily usage section
        daily_usage = data.get("daily_usage", [])
        if daily_usage:
            output.write("# Daily Usage\n")
            writer = csv.DictWriter(
                output,
                fieldnames=["timestamp", "value"]
            )
            writer.writeheader()
            for row in daily_usage:
                writer.writerow({
                    "timestamp": row.get("timestamp", ""),
                    "value": f"${row.get('value', 0):.2f}" if isinstance(row.get("value"), float) else row.get("value", 0)
                })
            output.write("\n")
        
        # Write model breakdown section
        model_breakdown = data.get("model_breakdown", [])
        if model_breakdown:
            output.write("# Model Breakdown\n")
            writer = csv.DictWriter(
                output,
                fieldnames=["model", "cost", "tokens", "requests", "percentage"]
            )
            writer.writeheader()
            for row in model_breakdown:
                writer.writerow({
                    "model": row.get("model", ""),
                    "cost": f"${row.get('cost', 0):.2f}",
                    "tokens": row.get("tokens", 0),
                    "requests": row.get("requests", 0),
                    "percentage": f"{row.get('percentage', 0):.1f}%"
                })
            output.write("\n")
        
        # Write team comparison section
        team_comparison = data.get("team_comparison", [])
        if team_comparison:
            output.write("# Team Comparison\n")
            writer = csv.DictWriter(
                output,
                fieldnames=["team_id", "team_alias", "cost", "tokens", "requests"]
            )
            writer.writeheader()
            for row in team_comparison:
                writer.writerow({
                    "team_id": row.get("team_id", ""),
                    "team_alias": row.get("team_alias", ""),
                    "cost": f"${row.get('cost', 0):.2f}",
                    "tokens": row.get("tokens", 0),
                    "requests": row.get("requests", 0)
                })
            output.write("\n")
        
        return output.getvalue()
    
    def generate_json(self, data: Dict[str, Any]) -> str:
        """
        Generate JSON export from data.
        
        Requirements: 16.6
        
        Args:
            data: Export data dictionary.
        
        Returns:
            JSON formatted string.
        """
        import json
        return json.dumps(data, indent=2, default=str)
    
    async def stream_export(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        format: str = "csv",
        team_id: Optional[str] = None,
        chunk_size: int = 1000
    ):
        """
        Stream export data for large datasets.
        
        This is an async generator that yields chunks of data,
        suitable for streaming responses.
        
        Requirements: 16.6
        
        Args:
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            format: Export format ('csv' or 'json').
            team_id: Optional team ID to filter by.
            chunk_size: Number of records per chunk.
        
        Yields:
            String chunks of exported data.
        """
        import csv
        import io
        import json
        
        # For streaming, we'll yield data in chunks
        # First, yield the header/summary
        summary = await self.metrics_service.get_usage_summary(
            organization_id=organization_id,
            team_id=team_id,
            start_date=start_date,
            end_date=end_date
        )
        
        if format == "json":
            # Start JSON object
            yield '{\n'
            yield f'  "organization_id": "{organization_id}",\n'
            if team_id:
                yield f'  "team_id": "{team_id}",\n'
            yield f'  "period": {{"start_date": "{start_date}", "end_date": "{end_date}"}},\n'
            yield f'  "exported_at": "{datetime.utcnow().isoformat()}",\n'
            yield f'  "summary": {json.dumps(summary)},\n'
            yield '  "daily_usage": [\n'
        else:
            # CSV header
            yield "# Usage Data Export\n"
            yield f"Organization ID,{organization_id}\n"
            if team_id:
                yield f"Team ID,{team_id}\n"
            yield f"Period,{start_date} to {end_date}\n"
            yield f"Exported At,{datetime.utcnow().isoformat()}\n\n"
            yield "# Summary\n"
            yield f"Total Requests,{summary.get('total_requests', 0)}\n"
            yield f"Total Tokens,{summary.get('total_tokens', 0)}\n"
            yield f"Total Cost,${summary.get('total_cost', 0):.2f}\n"
            yield f"Unique Users,{summary.get('unique_users', 0)}\n\n"
            yield "# Daily Usage\n"
            yield "timestamp,value\n"
        
        # Stream daily data
        time_series = await self.metrics_service.get_time_series(
            organization_id=organization_id,
            metric="cost",
            granularity="day",
            start_date=start_date,
            end_date=end_date,
            team_id=team_id
        )
        
        for i, record in enumerate(time_series):
            if format == "json":
                prefix = "    " if i == 0 else ",\n    "
                yield f'{prefix}{json.dumps(record)}'
            else:
                value = record.get("value", 0)
                if isinstance(value, float):
                    yield f"{record.get('timestamp', '')},${value:.2f}\n"
                else:
                    yield f"{record.get('timestamp', '')},{value}\n"
        
        if format == "json":
            yield '\n  ]\n}\n'
        
        logger.debug(f"Streamed export for org={organization_id}, records={len(time_series)}")
