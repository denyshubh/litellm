"""
Dashboard REST API Endpoints

Provides REST API endpoints for dashboard metrics and analytics:
- /custom/dashboard/summary - Get dashboard summary metrics
- /custom/dashboard/time-series - Get time series data for charts
- /custom/dashboard/models - Get model usage breakdown
- /custom/dashboard/teams - Get team comparison
- /custom/dashboard/export - Export usage data (CSV/JSON)

Requirements: 16.5
"""

import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/custom/dashboard", tags=["custom-enterprise-dashboard"])


# ============================================================================
# Request/Response Models
# ============================================================================

class UsageSummaryResponse(BaseModel):
    """Response model for usage summary."""
    total_requests: int = Field(..., description="Total number of requests")
    total_tokens: int = Field(..., description="Total tokens used")
    total_cost: float = Field(..., description="Total cost in USD")
    unique_users: int = Field(..., description="Number of unique users")
    period: Dict[str, str] = Field(..., description="Date range of the summary")


class TimeSeriesDataPoint(BaseModel):
    """Single data point in time series."""
    timestamp: str = Field(..., description="Timestamp (YYYY-MM-DD or ISO format)")
    value: float = Field(..., description="Metric value at this timestamp")


class TimeSeriesResponse(BaseModel):
    """Response model for time series data."""
    metric: str = Field(..., description="Metric type (requests, tokens, cost)")
    granularity: str = Field(..., description="Time granularity (hour, day, week)")
    data: List[TimeSeriesDataPoint] = Field(..., description="Time series data points")


class ModelBreakdownItem(BaseModel):
    """Single model in breakdown."""
    model: str = Field(..., description="Model name")
    cost: float = Field(..., description="Total cost for this model")
    tokens: int = Field(..., description="Total tokens for this model")
    requests: int = Field(..., description="Total requests for this model")
    percentage: float = Field(..., description="Percentage of total cost")


class ModelBreakdownResponse(BaseModel):
    """Response model for model breakdown."""
    organization_id: str = Field(..., description="Organization ID")
    team_id: Optional[str] = Field(None, description="Team ID if filtered")
    period: Dict[str, str] = Field(..., description="Date range")
    models: List[ModelBreakdownItem] = Field(..., description="Model breakdown data")


class TeamComparisonItem(BaseModel):
    """Single team in comparison."""
    team_id: str = Field(..., description="Team ID")
    team_alias: str = Field(..., description="Team display name")
    cost: float = Field(..., description="Total cost for this team")
    tokens: int = Field(..., description="Total tokens for this team")
    requests: int = Field(..., description="Total requests for this team")


class TeamComparisonResponse(BaseModel):
    """Response model for team comparison."""
    organization_id: str = Field(..., description="Organization ID")
    period: Dict[str, str] = Field(..., description="Date range")
    teams: List[TeamComparisonItem] = Field(..., description="Team comparison data")


class UserLeaderboardItem(BaseModel):
    """Single user in leaderboard."""
    rank: int = Field(..., description="User rank")
    user_id: str = Field(..., description="User ID")
    cost: float = Field(..., description="Total cost for this user")
    tokens: int = Field(..., description="Total tokens for this user")
    requests: int = Field(..., description="Total requests for this user")


class UserLeaderboardResponse(BaseModel):
    """Response model for user leaderboard."""
    organization_id: str = Field(..., description="Organization ID")
    team_id: Optional[str] = Field(None, description="Team ID if filtered")
    period: Dict[str, str] = Field(..., description="Date range")
    users: List[UserLeaderboardItem] = Field(..., description="User leaderboard data")


# ============================================================================
# Dependency Injection
# ============================================================================

_prisma_client = None
_metrics_service = None
_data_exporter = None


def get_metrics_service():
    """Get the MetricsService instance."""
    if _metrics_service is None:
        raise HTTPException(status_code=500, detail="Metrics service not initialized")
    return _metrics_service


def get_data_exporter():
    """Get the DataExporter instance."""
    if _data_exporter is None:
        raise HTTPException(status_code=500, detail="Data exporter not initialized")
    return _data_exporter


def init_dashboard_handlers(prisma_client: Any) -> None:
    """
    Initialize dashboard handlers.
    
    Args:
        prisma_client: The Prisma client for database operations.
    """
    global _prisma_client, _metrics_service, _data_exporter
    
    from litellm_custom_enterprise.dashboard.metrics import MetricsService, DataExporter
    
    _prisma_client = prisma_client
    _metrics_service = MetricsService(prisma_client)
    _data_exporter = DataExporter(prisma_client, _metrics_service)
    
    logger.info("Enterprise dashboard handlers initialized")


def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)


def require_dashboard_access(request: Request) -> TenantContext:
    """Require dashboard access (any authenticated user)."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    return context


def validate_tenant_access(
    context: TenantContext,
    organization_id: str,
    team_id: Optional[str] = None
) -> None:
    """
    Validate that the user has access to the requested organization/team.
    
    Requirements: 16.7 (tenant isolation)
    
    Args:
        context: The tenant context from the request.
        organization_id: The requested organization ID.
        team_id: Optional team ID to validate.
    
    Raises:
        HTTPException: If access is denied.
    """
    # Validate organization access
    if context.organization_id != organization_id:
        raise HTTPException(
            status_code=403,
            detail="Access denied: organization mismatch"
        )
    
    # Validate team access if specified
    if team_id and context.team_id and context.team_id != team_id:
        # Team members can only see their own team
        if context.role == TenantRole.TEAM_MEMBER:
            raise HTTPException(
                status_code=403,
                detail="Access denied: team mismatch"
            )


# ============================================================================
# Dashboard Endpoints
# Requirements: 16.5
# ============================================================================

@router.get(
    "/summary",
    response_model=UsageSummaryResponse,
    summary="Get dashboard summary",
    description="Get aggregated usage metrics for dashboard cards."
)
async def get_dashboard_summary(
    organization_id: str = Query(..., description="Organization ID"),
    team_id: Optional[str] = Query(None, description="Optional team ID filter"),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    request: Request = None,
    metrics=Depends(get_metrics_service)
) -> UsageSummaryResponse:
    """
    Get dashboard summary metrics.
    
    Returns aggregated metrics including total requests, tokens,
    cost, and unique users for the specified organization/team.
    
    Requirements: 16.1, 16.5, 16.7
    """
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        validate_tenant_access(context, organization_id, team_id)
    
    try:
        summary = await metrics.get_usage_summary(
            organization_id=organization_id,
            team_id=team_id,
            start_date=start_date,
            end_date=end_date
        )
        
        return UsageSummaryResponse(
            total_requests=summary.get("total_requests", 0),
            total_tokens=summary.get("total_tokens", 0),
            total_cost=summary.get("total_cost", 0.0),
            unique_users=summary.get("unique_users", 0),
            period=summary.get("period", {})
        )
        
    except Exception as e:
        logger.exception(f"Failed to get dashboard summary: {e}")
        raise HTTPException(status_code=500, detail="Failed to get dashboard summary")


@router.get(
    "/time-series",
    response_model=TimeSeriesResponse,
    summary="Get time series data",
    description="Get time series data for dashboard charts."
)
async def get_time_series_data(
    organization_id: str = Query(..., description="Organization ID"),
    metric: str = Query("cost", description="Metric type (requests, tokens, cost)"),
    granularity: str = Query("day", description="Time granularity (hour, day, week)"),
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    team_id: Optional[str] = Query(None, description="Optional team ID filter"),
    request: Request = None,
    metrics=Depends(get_metrics_service)
) -> TimeSeriesResponse:
    """
    Get time series data for charts.
    
    Returns time series data for the specified metric with
    configurable granularity.
    
    Requirements: 16.2, 16.5, 16.7
    """
    # Validate inputs
    if metric not in ["requests", "tokens", "cost"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid metric. Use 'requests', 'tokens', or 'cost'"
        )
    
    if granularity not in ["hour", "day", "week"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid granularity. Use 'hour', 'day', or 'week'"
        )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        validate_tenant_access(context, organization_id, team_id)
    
    try:
        data = await metrics.get_time_series(
            organization_id=organization_id,
            metric=metric,
            granularity=granularity,
            start_date=start_date,
            end_date=end_date,
            team_id=team_id
        )
        
        return TimeSeriesResponse(
            metric=metric,
            granularity=granularity,
            data=[
                TimeSeriesDataPoint(
                    timestamp=d.get("timestamp", ""),
                    value=d.get("value", 0)
                )
                for d in data
            ]
        )
        
    except Exception as e:
        logger.exception(f"Failed to get time series data: {e}")
        raise HTTPException(status_code=500, detail="Failed to get time series data")


@router.get(
    "/models",
    response_model=ModelBreakdownResponse,
    summary="Get model breakdown",
    description="Get usage breakdown by model for pie charts."
)
async def get_model_breakdown(
    organization_id: str = Query(..., description="Organization ID"),
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    team_id: Optional[str] = Query(None, description="Optional team ID filter"),
    request: Request = None,
    metrics=Depends(get_metrics_service)
) -> ModelBreakdownResponse:
    """
    Get model usage breakdown.
    
    Returns usage statistics grouped by model, suitable for
    pie charts or bar charts.
    
    Requirements: 16.4, 16.5, 16.7
    """
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        validate_tenant_access(context, organization_id, team_id)
    
    try:
        data = await metrics.get_model_breakdown(
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            team_id=team_id
        )
        
        return ModelBreakdownResponse(
            organization_id=organization_id,
            team_id=team_id,
            period={"start_date": start_date, "end_date": end_date},
            models=[
                ModelBreakdownItem(
                    model=m.get("model", "unknown"),
                    cost=m.get("cost", 0.0),
                    tokens=m.get("tokens", 0),
                    requests=m.get("requests", 0),
                    percentage=m.get("percentage", 0.0)
                )
                for m in data
            ]
        )
        
    except Exception as e:
        logger.exception(f"Failed to get model breakdown: {e}")
        raise HTTPException(status_code=500, detail="Failed to get model breakdown")


@router.get(
    "/teams",
    response_model=TeamComparisonResponse,
    summary="Get team comparison",
    description="Get usage comparison across teams for bar charts."
)
async def get_team_comparison(
    organization_id: str = Query(..., description="Organization ID"),
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    request: Request = None,
    metrics=Depends(get_metrics_service)
) -> TeamComparisonResponse:
    """
    Get team comparison data.
    
    Returns usage statistics for all teams in the organization,
    suitable for comparison bar charts.
    
    Requirements: 16.3, 16.5, 16.7
    """
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        validate_tenant_access(context, organization_id)
        
        # Only org admins and team admins can see all teams
        if context.role == TenantRole.TEAM_MEMBER:
            raise HTTPException(
                status_code=403,
                detail="Team members cannot view organization-wide team comparison"
            )
    
    try:
        data = await metrics.get_team_comparison(
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date
        )
        
        return TeamComparisonResponse(
            organization_id=organization_id,
            period={"start_date": start_date, "end_date": end_date},
            teams=[
                TeamComparisonItem(
                    team_id=t.get("team_id", ""),
                    team_alias=t.get("team_alias", ""),
                    cost=t.get("cost", 0.0),
                    tokens=t.get("tokens", 0),
                    requests=t.get("requests", 0)
                )
                for t in data
            ]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to get team comparison: {e}")
        raise HTTPException(status_code=500, detail="Failed to get team comparison")


@router.get(
    "/users",
    response_model=UserLeaderboardResponse,
    summary="Get user leaderboard",
    description="Get top users by usage."
)
async def get_user_leaderboard(
    organization_id: str = Query(..., description="Organization ID"),
    team_id: Optional[str] = Query(None, description="Optional team ID filter"),
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    limit: int = Query(10, ge=1, le=100, description="Maximum users to return"),
    request: Request = None,
    metrics=Depends(get_metrics_service)
) -> UserLeaderboardResponse:
    """
    Get user leaderboard.
    
    Returns top users ranked by usage (cost).
    
    Requirements: 16.1, 16.5, 16.7
    """
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        validate_tenant_access(context, organization_id, team_id)
    
    # Set default dates
    if not end_date:
        end_date = datetime.utcnow().strftime("%Y-%m-%d")
    if not start_date:
        start_date = (datetime.utcnow() - timedelta(days=30)).strftime("%Y-%m-%d")
    
    try:
        data = await metrics.get_user_leaderboard(
            organization_id=organization_id,
            team_id=team_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit
        )
        
        return UserLeaderboardResponse(
            organization_id=organization_id,
            team_id=team_id,
            period={"start_date": start_date, "end_date": end_date},
            users=[
                UserLeaderboardItem(
                    rank=u.get("rank", 0),
                    user_id=u.get("user_id", ""),
                    cost=u.get("cost", 0.0),
                    tokens=u.get("tokens", 0),
                    requests=u.get("requests", 0)
                )
                for u in data
            ]
        )
        
    except Exception as e:
        logger.exception(f"Failed to get user leaderboard: {e}")
        raise HTTPException(status_code=500, detail="Failed to get user leaderboard")


@router.get(
    "/export",
    summary="Export usage data",
    description="Export usage data in CSV or JSON format."
)
async def export_usage_data(
    organization_id: str = Query(..., description="Organization ID"),
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    format: str = Query("csv", description="Export format (csv, json)"),
    team_id: Optional[str] = Query(None, description="Optional team ID filter"),
    include_models: bool = Query(True, description="Include model breakdown"),
    include_teams: bool = Query(True, description="Include team breakdown"),
    stream: bool = Query(False, description="Use streaming response for large exports"),
    request: Request = None,
    exporter=Depends(get_data_exporter)
):
    """
    Export usage data.
    
    Exports usage data in CSV or JSON format. Supports streaming
    for large datasets.
    
    Requirements: 16.5, 16.6, 16.7
    """
    # Validate format
    if format not in ["csv", "json"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid format. Use 'csv' or 'json'"
        )
    
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context:
        validate_tenant_access(context, organization_id, team_id)
    
    try:
        # Determine content type and filename
        if format == "csv":
            media_type = "text/csv"
            filename = f"usage_export_{organization_id}_{start_date}_{end_date}.csv"
        else:
            media_type = "application/json"
            filename = f"usage_export_{organization_id}_{start_date}_{end_date}.json"
        
        if stream:
            # Use streaming response for large exports
            async def generate():
                async for chunk in exporter.stream_export(
                    organization_id=organization_id,
                    start_date=start_date,
                    end_date=end_date,
                    format=format,
                    team_id=team_id
                ):
                    yield chunk
            
            return StreamingResponse(
                generate(),
                media_type=media_type,
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        else:
            # Regular export
            content = await exporter.export_usage_data(
                organization_id=organization_id,
                start_date=start_date,
                end_date=end_date,
                format=format,
                team_id=team_id,
                include_models=include_models,
                include_teams=include_teams
            )
            
            return StreamingResponse(
                iter([content]),
                media_type=media_type,
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        
    except Exception as e:
        logger.exception(f"Failed to export usage data: {e}")
        raise HTTPException(status_code=500, detail="Failed to export usage data")
