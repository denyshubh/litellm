"""
Report Generator

Generates cost reports for organizations, teams, and users.

Requirements: 10.1, 10.2, 10.3, 10.6
"""

import csv
import io
import json
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from litellm_custom_enterprise.types.billing import CostReport

# Configure logging
logger = logging.getLogger(__name__)


class ReportGenerator:
    """
    Generates cost reports.
    
    This class provides:
    - Cost report generation by entity
    - CSV and JSON export formats
    - Date range filtering
    - Model and team breakdowns
    
    Requirements: 10.1, 10.2, 10.3, 10.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        cost_aggregator: CostAggregator for data queries
    """
    
    def __init__(
        self,
        prisma_client: Any,
        cost_aggregator: Optional[Any] = None
    ):
        """
        Initialize the ReportGenerator.
        
        Args:
            prisma_client: The Prisma client for database operations.
            cost_aggregator: Optional CostAggregator for data queries.
        """
        self.prisma_client = prisma_client
        self.cost_aggregator = cost_aggregator
    
    async def generate_organization_report(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        include_teams: bool = True,
        include_users: bool = False,
        include_models: bool = True
    ) -> CostReport:
        """
        Generate cost report for an organization.
        
        Requirements: 10.1, 10.3
        
        Args:
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            include_teams: Include team breakdown.
            include_users: Include user breakdown.
            include_models: Include model breakdown.
        
        Returns:
            CostReport with aggregated data.
        """
        report_id = str(uuid.uuid4())
        
        # Get daily breakdown
        daily_breakdown = await self._get_daily_breakdown(
            "organization", organization_id, start_date, end_date
        )
        
        # Calculate totals
        total_cost = sum(d.get("cost", 0) for d in daily_breakdown)
        total_tokens = sum(d.get("tokens", 0) for d in daily_breakdown)
        total_requests = sum(d.get("requests", 0) for d in daily_breakdown)
        
        # Get model breakdown
        model_breakdown = []
        if include_models and self.cost_aggregator:
            model_breakdown = await self.cost_aggregator.get_model_breakdown(
                organization_id, start_date, end_date
            )
        
        # Get team breakdown
        team_breakdown = []
        if include_teams:
            team_breakdown = await self._get_team_breakdown(
                organization_id, start_date, end_date
            )
        
        # Get user breakdown
        user_breakdown = []
        if include_users:
            user_breakdown = await self._get_user_breakdown(
                organization_id, start_date, end_date
            )
        
        return CostReport(
            report_id=report_id,
            generated_at=datetime.utcnow(),
            start_date=start_date,
            end_date=end_date,
            organization_id=organization_id,
            team_id=None,
            total_cost=total_cost,
            total_tokens=total_tokens,
            total_requests=total_requests,
            daily_breakdown=daily_breakdown,
            model_breakdown=model_breakdown,
            team_breakdown=team_breakdown,
            user_breakdown=user_breakdown
        )
    
    async def generate_team_report(
        self,
        team_id: str,
        organization_id: str,
        start_date: str,
        end_date: str,
        include_users: bool = True,
        include_models: bool = True
    ) -> CostReport:
        """
        Generate cost report for a team.
        
        Requirements: 10.1
        
        Args:
            team_id: The team ID.
            organization_id: The organization ID.
            start_date: Start date (YYYY-MM-DD).
            end_date: End date (YYYY-MM-DD).
            include_users: Include user breakdown.
            include_models: Include model breakdown.
        
        Returns:
            CostReport with aggregated data.
        """
        report_id = str(uuid.uuid4())
        
        # Get daily breakdown
        daily_breakdown = await self._get_daily_breakdown(
            "team", team_id, start_date, end_date
        )
        
        # Calculate totals
        total_cost = sum(d.get("cost", 0) for d in daily_breakdown)
        total_tokens = sum(d.get("tokens", 0) for d in daily_breakdown)
        total_requests = sum(d.get("requests", 0) for d in daily_breakdown)
        
        # Get model breakdown (team-specific)
        model_breakdown = []
        if include_models:
            model_breakdown = await self._get_team_model_breakdown(
                team_id, start_date, end_date
            )
        
        # Get user breakdown
        user_breakdown = []
        if include_users:
            user_breakdown = await self._get_team_user_breakdown(
                team_id, start_date, end_date
            )
        
        return CostReport(
            report_id=report_id,
            generated_at=datetime.utcnow(),
            start_date=start_date,
            end_date=end_date,
            organization_id=organization_id,
            team_id=team_id,
            total_cost=total_cost,
            total_tokens=total_tokens,
            total_requests=total_requests,
            daily_breakdown=daily_breakdown,
            model_breakdown=model_breakdown,
            team_breakdown=[],
            user_breakdown=user_breakdown
        )
    
    def export_to_csv(self, report: CostReport) -> str:
        """
        Export report to CSV format.
        
        Requirements: 10.2
        
        Args:
            report: The CostReport to export.
        
        Returns:
            CSV string.
        """
        output = io.StringIO()
        
        # Write summary section
        output.write("# Cost Report Summary\n")
        output.write(f"Report ID,{report.report_id}\n")
        output.write(f"Generated At,{report.generated_at.isoformat()}\n")
        output.write(f"Organization ID,{report.organization_id}\n")
        if report.team_id:
            output.write(f"Team ID,{report.team_id}\n")
        output.write(f"Period,{report.start_date} to {report.end_date}\n")
        output.write(f"Total Cost,${report.total_cost:.2f}\n")
        output.write(f"Total Tokens,{report.total_tokens}\n")
        output.write(f"Total Requests,{report.total_requests}\n")
        output.write("\n")
        
        # Write daily breakdown
        if report.daily_breakdown:
            output.write("# Daily Breakdown\n")
            writer = csv.DictWriter(
                output,
                fieldnames=["date", "cost", "tokens", "requests"]
            )
            writer.writeheader()
            for row in report.daily_breakdown:
                writer.writerow({
                    "date": row.get("date", ""),
                    "cost": f"${row.get('cost', 0):.2f}",
                    "tokens": row.get("tokens", 0),
                    "requests": row.get("requests", 0)
                })
            output.write("\n")
        
        # Write model breakdown
        if report.model_breakdown:
            output.write("# Model Breakdown\n")
            writer = csv.DictWriter(
                output,
                fieldnames=["model", "cost", "tokens", "requests"]
            )
            writer.writeheader()
            for row in report.model_breakdown:
                writer.writerow({
                    "model": row.get("model", ""),
                    "cost": f"${row.get('cost', 0):.2f}",
                    "tokens": row.get("tokens", 0),
                    "requests": row.get("requests", 0)
                })
            output.write("\n")
        
        # Write team breakdown
        if report.team_breakdown:
            output.write("# Team Breakdown\n")
            writer = csv.DictWriter(
                output,
                fieldnames=["team_id", "team_alias", "cost", "tokens", "requests"]
            )
            writer.writeheader()
            for row in report.team_breakdown:
                writer.writerow({
                    "team_id": row.get("team_id", ""),
                    "team_alias": row.get("team_alias", ""),
                    "cost": f"${row.get('cost', 0):.2f}",
                    "tokens": row.get("tokens", 0),
                    "requests": row.get("requests", 0)
                })
            output.write("\n")
        
        return output.getvalue()
    
    def export_to_json(self, report: CostReport) -> str:
        """
        Export report to JSON format.
        
        Requirements: 10.2
        
        Args:
            report: The CostReport to export.
        
        Returns:
            JSON string.
        """
        data = {
            "report_id": report.report_id,
            "generated_at": report.generated_at.isoformat(),
            "organization_id": report.organization_id,
            "team_id": report.team_id,
            "period": {
                "start_date": report.start_date,
                "end_date": report.end_date
            },
            "summary": {
                "total_cost": report.total_cost,
                "total_tokens": report.total_tokens,
                "total_requests": report.total_requests
            },
            "daily_breakdown": report.daily_breakdown,
            "model_breakdown": report.model_breakdown,
            "team_breakdown": report.team_breakdown,
            "user_breakdown": report.user_breakdown
        }
        
        return json.dumps(data, indent=2, default=str)
    
    async def _get_daily_breakdown(
        self,
        entity_type: str,
        entity_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """Get daily cost breakdown."""
        try:
            if entity_type == "organization":
                records = await self.prisma_client.db.litellm_dailyorganizationspend.find_many(
                    where={
                        "organization_id": entity_id,
                        "date": {"gte": start_date, "lte": end_date}
                    },
                    order={"date": "asc"}
                )
            elif entity_type == "team":
                records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                    where={
                        "team_id": entity_id,
                        "date": {"gte": start_date, "lte": end_date}
                    },
                    order={"date": "asc"}
                )
            else:
                return []
            
            return [
                {
                    "date": r.date,
                    "cost": float(r.spend or 0),
                    "tokens": int(r.total_tokens or 0),
                    "requests": int(r.request_count or 0)
                }
                for r in records
            ]
            
        except Exception as e:
            logger.warning(f"Failed to get daily breakdown: {e}")
            return []
    
    async def _get_team_breakdown(
        self,
        organization_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """Get cost breakdown by team."""
        try:
            # Get all teams in organization
            teams = await self.prisma_client.db.litellm_teamtable.find_many(
                where={"organization_id": organization_id}
            )
            
            team_costs = []
            for team in teams:
                records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                    where={
                        "team_id": team.team_id,
                        "date": {"gte": start_date, "lte": end_date}
                    }
                )
                
                total_cost = sum(float(r.spend or 0) for r in records)
                total_tokens = sum(int(r.total_tokens or 0) for r in records)
                total_requests = sum(int(r.request_count or 0) for r in records)
                
                if total_cost > 0 or total_requests > 0:
                    team_costs.append({
                        "team_id": team.team_id,
                        "team_alias": team.team_alias,
                        "cost": total_cost,
                        "tokens": total_tokens,
                        "requests": total_requests
                    })
            
            # Sort by cost descending
            return sorted(team_costs, key=lambda x: x["cost"], reverse=True)
            
        except Exception as e:
            logger.warning(f"Failed to get team breakdown: {e}")
            return []
    
    async def _get_user_breakdown(
        self,
        organization_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """Get cost breakdown by user."""
        # This would require user-level spend tracking
        # For now, return empty list
        return []
    
    async def _get_team_model_breakdown(
        self,
        team_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """Get model breakdown for a team."""
        try:
            records = await self.prisma_client.db.litellm_dailyteamspend.find_many(
                where={
                    "team_id": team_id,
                    "date": {"gte": start_date, "lte": end_date}
                }
            )
            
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
            
            return sorted(
                list(model_costs.values()),
                key=lambda x: x["cost"],
                reverse=True
            )
            
        except Exception as e:
            logger.warning(f"Failed to get team model breakdown: {e}")
            return []
    
    async def _get_team_user_breakdown(
        self,
        team_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """Get user breakdown for a team."""
        # This would require user-level spend tracking per team
        return []
