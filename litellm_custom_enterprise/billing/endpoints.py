"""
Billing REST API Endpoints

Provides REST API endpoints for cost tracking, budget management, and reports:
- /custom/costs/* - Cost queries
- /custom/budgets/* - Budget management
- /custom/reports/* - Report generation

Requirements: 8.7, 9.7, 10.7
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from litellm_custom_enterprise.types.billing import BudgetPeriod
from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/custom", tags=["custom-enterprise-billing"])


# ============================================================================
# Request/Response Models
# ============================================================================

class CostQueryResponse(BaseModel):
    """Response model for cost queries."""
    entity_type: str
    entity_id: str
    start_date: str
    end_date: str
    total_cost: float
    total_tokens: int
    total_requests: int
    data: List[Dict[str, Any]]


class ModelBreakdownResponse(BaseModel):
    """Response model for model breakdown."""
    organization_id: str
    start_date: str
    end_date: str
    models: List[Dict[str, Any]]


class BudgetStatusResponse(BaseModel):
    """Response model for budget status."""
    entity_type: str
    entity_id: str
    status: str
    current_spend: float
    budget_limit: float
    remaining: float
    reset_at: Optional[str] = None


class SetBudgetRequest(BaseModel):
    """Request model for setting budget."""
    max_budget: Optional[float] = Field(None, description="Hard budget limit")
    soft_budget: Optional[float] = Field(None, description="Soft budget limit for alerts")
    budget_duration: Optional[str] = Field(None, description="Budget period (daily, weekly, monthly)")


class ReportRequest(BaseModel):
    """Request model for report generation."""
    start_date: str = Field(..., description="Start date (YYYY-MM-DD)")
    end_date: str = Field(..., description="End date (YYYY-MM-DD)")
    include_teams: bool = Field(default=True, description="Include team breakdown")
    include_users: bool = Field(default=False, description="Include user breakdown")
    include_models: bool = Field(default=True, description="Include model breakdown")


class ReportResponse(BaseModel):
    """Response model for reports."""
    report_id: str
    generated_at: str
    organization_id: str
    team_id: Optional[str] = None
    start_date: str
    end_date: str
    total_cost: float
    total_tokens: int
    total_requests: int


# ============================================================================
# Dependency Injection
# ============================================================================

_prisma_client = None
_cost_tracker = None
_cost_aggregator = None
_budget_manager = None
_report_generator = None


def get_cost_aggregator():
    """Get the CostAggregator instance."""
    if _cost_aggregator is None:
        raise HTTPException(status_code=500, detail="Cost aggregator not initialized")
    return _cost_aggregator


def get_budget_manager():
    """Get the BudgetManager instance."""
    if _budget_manager is None:
        raise HTTPException(status_code=500, detail="Budget manager not initialized")
    return _budget_manager


def get_report_generator():
    """Get the ReportGenerator instance."""
    if _report_generator is None:
        raise HTTPException(status_code=500, detail="Report generator not initialized")
    return _report_generator


def init_billing_handlers(
    prisma_client: Any,
    alert_callback: Optional[Any] = None
) -> None:
    """
    Initialize billing handlers.
    
    Args:
        prisma_client: The Prisma client for database operations.
        alert_callback: Optional callback for budget alerts.
    """
    global _prisma_client, _cost_tracker, _cost_aggregator, _budget_manager, _report_generator
    
    from litellm_custom_enterprise.billing.cost_tracker import CostTracker, CostAggregator
    from litellm_custom_enterprise.billing.budget_manager import BudgetManager
    from litellm_custom_enterprise.billing.reports import ReportGenerator
    
    _prisma_client = prisma_client
    _cost_tracker = CostTracker(prisma_client)
    _cost_aggregator = CostAggregator(prisma_client)
    _budget_manager = BudgetManager(prisma_client, alert_callback, _cost_aggregator)
    _report_generator = ReportGenerator(prisma_client, _cost_aggregator)
    
    logger.info("Enterprise billing handlers initialized")


def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)


def require_budget_read(request: Request) -> TenantContext:
    """Require budget read permission."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    return context


def require_budget_write(request: Request) -> TenantContext:
    """Require budget write permission (org admin only)."""
    context = get_tenant_context_from_request(request)
    if context is None:
        raise HTTPException(status_code=403, detail="Tenant context required")
    if context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(status_code=403, detail="Organization admin privileges required")
    return context


# ============================================================================
# Cost Endpoints
# Requirements: 8.7
# ============================================================================

@router.get(
    "/costs/organization/{organization_id}",
    response_model=CostQueryResponse,
    summary="Get organization costs",
    description="Get cost data for an organization within a date range."
)
async def get_organization_costs(
    organization_id: str,
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    group_by: str = Query("day", description="Grouping (day, week, month)"),
    request: Request = None,
    aggregator=Depends(get_cost_aggregator)
) -> CostQueryResponse:
    """Get organization costs."""
    # Validate tenant access
    context = get_tenant_context_from_request(request)
    if context and context.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    try:
        data = await aggregator.get_organization_costs(
            organization_id, start_date, end_date, group_by
        )
        
        total_cost = sum(d.get("cost", 0) for d in data)
        total_tokens = sum(d.get("tokens", 0) for d in data)
        total_requests = sum(d.get("requests", 0) for d in data)
        
        return CostQueryResponse(
            entity_type="organization",
            entity_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            total_cost=total_cost,
            total_tokens=total_tokens,
            total_requests=total_requests,
            data=data
        )
    except Exception as e:
        logger.exception(f"Failed to get organization costs: {e}")
        raise HTTPException(status_code=500, detail="Failed to get costs")


@router.get(
    "/costs/team/{team_id}",
    response_model=CostQueryResponse,
    summary="Get team costs",
    description="Get cost data for a team within a date range."
)
async def get_team_costs(
    team_id: str,
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    group_by: str = Query("day", description="Grouping (day, week, month)"),
    request: Request = None,
    aggregator=Depends(get_cost_aggregator)
) -> CostQueryResponse:
    """Get team costs."""
    try:
        data = await aggregator.get_team_costs(team_id, start_date, end_date, group_by)
        
        total_cost = sum(d.get("cost", 0) for d in data)
        total_tokens = sum(d.get("tokens", 0) for d in data)
        total_requests = sum(d.get("requests", 0) for d in data)
        
        return CostQueryResponse(
            entity_type="team",
            entity_id=team_id,
            start_date=start_date,
            end_date=end_date,
            total_cost=total_cost,
            total_tokens=total_tokens,
            total_requests=total_requests,
            data=data
        )
    except Exception as e:
        logger.exception(f"Failed to get team costs: {e}")
        raise HTTPException(status_code=500, detail="Failed to get costs")


@router.get(
    "/costs/models/{organization_id}",
    response_model=ModelBreakdownResponse,
    summary="Get model breakdown",
    description="Get cost breakdown by model for an organization."
)
async def get_model_breakdown(
    organization_id: str,
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    request: Request = None,
    aggregator=Depends(get_cost_aggregator)
) -> ModelBreakdownResponse:
    """Get model cost breakdown."""
    context = get_tenant_context_from_request(request)
    if context and context.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    try:
        models = await aggregator.get_model_breakdown(organization_id, start_date, end_date)
        
        return ModelBreakdownResponse(
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            models=models
        )
    except Exception as e:
        logger.exception(f"Failed to get model breakdown: {e}")
        raise HTTPException(status_code=500, detail="Failed to get model breakdown")


# ============================================================================
# Budget Endpoints
# Requirements: 9.7
# ============================================================================

@router.get(
    "/budgets/{entity_type}/{entity_id}",
    response_model=BudgetStatusResponse,
    summary="Get budget status",
    description="Get current budget status for an entity."
)
async def get_budget_status(
    entity_type: str,
    entity_id: str,
    request: Request = None,
    budget_mgr=Depends(get_budget_manager)
) -> BudgetStatusResponse:
    """Get budget status."""
    if entity_type not in ["organization", "team", "user", "key"]:
        raise HTTPException(status_code=400, detail="Invalid entity type")
    
    try:
        result = await budget_mgr.check_budget(entity_type, entity_id)
        
        return BudgetStatusResponse(
            entity_type=entity_type,
            entity_id=entity_id,
            status=result.status.value,
            current_spend=result.current_spend,
            budget_limit=result.budget_limit if result.budget_limit != float("inf") else -1,
            remaining=result.remaining if result.remaining != float("inf") else -1,
            reset_at=result.reset_at.isoformat() if result.reset_at else None
        )
    except Exception as e:
        logger.exception(f"Failed to get budget status: {e}")
        raise HTTPException(status_code=500, detail="Failed to get budget status")


@router.put(
    "/budgets/{entity_type}/{entity_id}",
    response_model=BudgetStatusResponse,
    summary="Set budget",
    description="Set budget configuration for an entity."
)
async def set_budget(
    entity_type: str,
    entity_id: str,
    data: SetBudgetRequest,
    request: Request = None,
    budget_mgr=Depends(get_budget_manager)
) -> BudgetStatusResponse:
    """Set budget configuration."""
    if entity_type not in ["organization", "team", "user", "key"]:
        raise HTTPException(status_code=400, detail="Invalid entity type")
    
    # Require org admin for budget changes
    context = get_tenant_context_from_request(request)
    if context and context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(status_code=403, detail="Organization admin privileges required")
    
    user_auth = getattr(request.state, "user_api_key_dict", None)
    updated_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
    
    try:
        await budget_mgr.set_budget(
            entity_type=entity_type,
            entity_id=entity_id,
            max_budget=data.max_budget,
            soft_budget=data.soft_budget,
            budget_duration=data.budget_duration,
            updated_by=updated_by
        )
        
        # Return updated status
        result = await budget_mgr.check_budget(entity_type, entity_id)
        
        return BudgetStatusResponse(
            entity_type=entity_type,
            entity_id=entity_id,
            status=result.status.value,
            current_spend=result.current_spend,
            budget_limit=result.budget_limit if result.budget_limit != float("inf") else -1,
            remaining=result.remaining if result.remaining != float("inf") else -1,
            reset_at=result.reset_at.isoformat() if result.reset_at else None
        )
    except Exception as e:
        logger.exception(f"Failed to set budget: {e}")
        raise HTTPException(status_code=500, detail="Failed to set budget")


# ============================================================================
# Report Endpoints
# Requirements: 10.7
# ============================================================================

@router.post(
    "/reports/organization/{organization_id}",
    response_model=ReportResponse,
    summary="Generate organization report",
    description="Generate a cost report for an organization."
)
async def generate_organization_report(
    organization_id: str,
    data: ReportRequest,
    request: Request = None,
    generator=Depends(get_report_generator)
) -> ReportResponse:
    """Generate organization cost report."""
    context = get_tenant_context_from_request(request)
    if context and context.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    try:
        report = await generator.generate_organization_report(
            organization_id=organization_id,
            start_date=data.start_date,
            end_date=data.end_date,
            include_teams=data.include_teams,
            include_users=data.include_users,
            include_models=data.include_models
        )
        
        return ReportResponse(
            report_id=report.report_id,
            generated_at=report.generated_at.isoformat(),
            organization_id=report.organization_id,
            team_id=report.team_id,
            start_date=report.start_date,
            end_date=report.end_date,
            total_cost=report.total_cost,
            total_tokens=report.total_tokens,
            total_requests=report.total_requests
        )
    except Exception as e:
        logger.exception(f"Failed to generate report: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate report")


@router.get(
    "/reports/organization/{organization_id}/export",
    summary="Export organization report",
    description="Export a cost report in CSV or JSON format."
)
async def export_organization_report(
    organization_id: str,
    start_date: str = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: str = Query(..., description="End date (YYYY-MM-DD)"),
    format: str = Query("csv", description="Export format (csv, json)"),
    request: Request = None,
    generator=Depends(get_report_generator)
):
    """Export organization cost report."""
    context = get_tenant_context_from_request(request)
    if context and context.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="Access denied")
    
    if format not in ["csv", "json"]:
        raise HTTPException(status_code=400, detail="Invalid format. Use 'csv' or 'json'")
    
    try:
        report = await generator.generate_organization_report(
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            include_teams=True,
            include_users=False,
            include_models=True
        )
        
        if format == "csv":
            content = generator.export_to_csv(report)
            media_type = "text/csv"
            filename = f"cost_report_{organization_id}_{start_date}_{end_date}.csv"
        else:
            content = generator.export_to_json(report)
            media_type = "application/json"
            filename = f"cost_report_{organization_id}_{start_date}_{end_date}.json"
        
        return StreamingResponse(
            iter([content]),
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except Exception as e:
        logger.exception(f"Failed to export report: {e}")
        raise HTTPException(status_code=500, detail="Failed to export report")


@router.post(
    "/reports/team/{team_id}",
    response_model=ReportResponse,
    summary="Generate team report",
    description="Generate a cost report for a team."
)
async def generate_team_report(
    team_id: str,
    organization_id: str = Query(..., description="Organization ID"),
    data: ReportRequest = None,
    request: Request = None,
    generator=Depends(get_report_generator)
) -> ReportResponse:
    """Generate team cost report."""
    try:
        report = await generator.generate_team_report(
            team_id=team_id,
            organization_id=organization_id,
            start_date=data.start_date,
            end_date=data.end_date,
            include_users=data.include_users,
            include_models=data.include_models
        )
        
        return ReportResponse(
            report_id=report.report_id,
            generated_at=report.generated_at.isoformat(),
            organization_id=report.organization_id,
            team_id=report.team_id,
            start_date=report.start_date,
            end_date=report.end_date,
            total_cost=report.total_cost,
            total_tokens=report.total_tokens,
            total_requests=report.total_requests
        )
    except Exception as e:
        logger.exception(f"Failed to generate team report: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate report")
