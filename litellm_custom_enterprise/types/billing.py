"""
Billing Type Definitions

Provides Pydantic models and enums for cost tracking, budget management,
and billing-related functionality.

Requirements: 8.1, 9.1, 9.2, 9.3, 9.4
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class BudgetPeriod(str, Enum):
    """
    Time periods for budget calculations and resets.
    
    Defines the supported budget period types:
    - DAILY: Budget resets every day at midnight UTC
    - WEEKLY: Budget resets every week on Monday at midnight UTC
    - MONTHLY: Budget resets on the first of each month at midnight UTC
    
    Requirements: 9.4
    """
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class BudgetStatus(str, Enum):
    """
    Status of budget utilization.
    
    Defines the possible states of budget consumption:
    - OK: Spending is within acceptable limits
    - SOFT_LIMIT_REACHED: Soft limit exceeded, alerts triggered but requests allowed
    - HARD_LIMIT_REACHED: Hard limit exceeded, requests blocked
    
    Requirements: 9.2, 9.3
    """
    OK = "ok"
    SOFT_LIMIT_REACHED = "soft_limit_reached"
    HARD_LIMIT_REACHED = "hard_limit_reached"


class BudgetCheckResult(BaseModel):
    """
    Result of a budget check operation.
    
    This model encapsulates the result of checking an entity's budget
    status, including current spend, limits, and remaining budget.
    
    Attributes:
        status: The current budget status
        current_spend: Amount spent in the current budget period
        budget_limit: The hard budget limit (or infinity if none)
        remaining: Amount remaining before hitting the hard limit
        reset_at: When the budget period resets (optional)
    
    Requirements: 9.1, 9.2, 9.3, 9.4
    """
    status: BudgetStatus = Field(
        ...,
        description="The current budget status"
    )
    current_spend: float = Field(
        ...,
        description="Amount spent in the current budget period"
    )
    budget_limit: float = Field(
        ...,
        description="The hard budget limit (or infinity if none)"
    )
    remaining: float = Field(
        ...,
        description="Amount remaining before hitting the hard limit"
    )
    reset_at: Optional[datetime] = Field(
        default=None,
        description="When the budget period resets"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "status": "ok",
                    "current_spend": 250.50,
                    "budget_limit": 1000.0,
                    "remaining": 749.50,
                    "reset_at": "2024-02-01T00:00:00Z"
                },
                {
                    "status": "soft_limit_reached",
                    "current_spend": 850.0,
                    "budget_limit": 1000.0,
                    "remaining": 150.0,
                    "reset_at": "2024-02-01T00:00:00Z"
                },
                {
                    "status": "hard_limit_reached",
                    "current_spend": 1000.0,
                    "budget_limit": 1000.0,
                    "remaining": 0.0,
                    "reset_at": "2024-02-01T00:00:00Z"
                }
            ]
        }
    }


class BudgetConfig(BaseModel):
    """
    Budget configuration for an entity.
    
    This model defines the budget settings for an organization, team,
    user, or API key.
    
    Attributes:
        entity_type: Type of entity (organization, team, user, key)
        entity_id: Unique identifier of the entity
        max_budget: Hard budget limit (requests blocked when exceeded)
        soft_budget: Soft budget limit (alerts triggered when exceeded)
        budget_period: Time period for budget calculations
        budget_reset_at: When the current budget period resets
    
    Requirements: 9.1, 9.2, 9.3, 9.4
    """
    entity_type: str = Field(
        ...,
        description="Type of entity (organization, team, user, key)"
    )
    entity_id: str = Field(
        ...,
        description="Unique identifier of the entity"
    )
    max_budget: Optional[float] = Field(
        default=None,
        description="Hard budget limit (requests blocked when exceeded)"
    )
    soft_budget: Optional[float] = Field(
        default=None,
        description="Soft budget limit (alerts triggered when exceeded)"
    )
    budget_period: Optional[BudgetPeriod] = Field(
        default=None,
        description="Time period for budget calculations"
    )
    budget_reset_at: Optional[datetime] = Field(
        default=None,
        description="When the current budget period resets"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "entity_type": "organization",
                    "entity_id": "org-123",
                    "max_budget": 10000.0,
                    "soft_budget": 8000.0,
                    "budget_period": "monthly",
                    "budget_reset_at": "2024-02-01T00:00:00Z"
                }
            ]
        }
    }


class CostRecord(BaseModel):
    """
    Record of cost for a single API request.
    
    This model represents the cost attribution for a completed API request,
    including all entity levels and token usage details.
    
    Attributes:
        request_id: Unique identifier for the request
        timestamp: When the request was completed
        organization_id: Organization that made the request
        team_id: Team that made the request (optional)
        user_id: User that made the request (optional)
        api_key: API key used for the request (hashed)
        model: The LLM model used
        provider: The LLM provider
        cost: Total cost of the request
        prompt_tokens: Number of prompt/input tokens
        completion_tokens: Number of completion/output tokens
        total_tokens: Total tokens used
        tags: Custom tags for cost allocation
    
    Requirements: 8.1, 8.3, 8.4, 8.5
    """
    request_id: str = Field(
        ...,
        description="Unique identifier for the request"
    )
    timestamp: datetime = Field(
        ...,
        description="When the request was completed"
    )
    organization_id: Optional[str] = Field(
        default=None,
        description="Organization that made the request"
    )
    team_id: Optional[str] = Field(
        default=None,
        description="Team that made the request"
    )
    user_id: Optional[str] = Field(
        default=None,
        description="User that made the request"
    )
    api_key: Optional[str] = Field(
        default=None,
        description="API key used for the request (hashed)"
    )
    model: str = Field(
        ...,
        description="The LLM model used"
    )
    provider: Optional[str] = Field(
        default=None,
        description="The LLM provider"
    )
    cost: float = Field(
        ...,
        description="Total cost of the request"
    )
    prompt_tokens: int = Field(
        default=0,
        description="Number of prompt/input tokens"
    )
    completion_tokens: int = Field(
        default=0,
        description="Number of completion/output tokens"
    )
    total_tokens: int = Field(
        default=0,
        description="Total tokens used"
    )
    tags: Dict[str, str] = Field(
        default_factory=dict,
        description="Custom tags for cost allocation"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "request_id": "req-abc-123",
                    "timestamp": "2024-01-15T10:30:00Z",
                    "organization_id": "org-123",
                    "team_id": "team-456",
                    "user_id": "user-789",
                    "api_key": "sk-***hashed***",
                    "model": "gpt-4",
                    "provider": "openai",
                    "cost": 0.05,
                    "prompt_tokens": 100,
                    "completion_tokens": 50,
                    "total_tokens": 150,
                    "tags": {"project": "chatbot", "environment": "production"}
                }
            ]
        }
    }


class DailySpendSummary(BaseModel):
    """
    Daily spend summary for an entity.
    
    This model aggregates spend data for a single day, used for
    budget tracking and reporting.
    
    Attributes:
        date: The date of the summary (YYYY-MM-DD)
        entity_type: Type of entity
        entity_id: Unique identifier of the entity
        total_cost: Total cost for the day
        total_tokens: Total tokens used for the day
        request_count: Number of requests for the day
        model_breakdown: Cost breakdown by model
    
    Requirements: 8.2, 8.6
    """
    date: str = Field(
        ...,
        description="The date of the summary (YYYY-MM-DD)"
    )
    entity_type: str = Field(
        ...,
        description="Type of entity"
    )
    entity_id: str = Field(
        ...,
        description="Unique identifier of the entity"
    )
    total_cost: float = Field(
        default=0.0,
        description="Total cost for the day"
    )
    total_tokens: int = Field(
        default=0,
        description="Total tokens used for the day"
    )
    request_count: int = Field(
        default=0,
        description="Number of requests for the day"
    )
    model_breakdown: Dict[str, float] = Field(
        default_factory=dict,
        description="Cost breakdown by model"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "date": "2024-01-15",
                    "entity_type": "organization",
                    "entity_id": "org-123",
                    "total_cost": 125.50,
                    "total_tokens": 250000,
                    "request_count": 1500,
                    "model_breakdown": {
                        "gpt-4": 100.0,
                        "gpt-3.5-turbo": 25.50
                    }
                }
            ]
        }
    }


class CostReport(BaseModel):
    """
    Cost report for a time period.
    
    This model represents a generated cost report with aggregated
    data and breakdowns.
    
    Attributes:
        report_id: Unique identifier for the report
        generated_at: When the report was generated
        start_date: Start of the reporting period
        end_date: End of the reporting period
        organization_id: Organization the report is for
        team_id: Team the report is for (optional)
        total_cost: Total cost for the period
        total_tokens: Total tokens for the period
        total_requests: Total requests for the period
        daily_breakdown: Cost breakdown by day
        model_breakdown: Cost breakdown by model
        team_breakdown: Cost breakdown by team (org reports only)
        user_breakdown: Cost breakdown by user
    
    Requirements: 10.1, 10.2, 10.3, 10.6
    """
    report_id: str = Field(
        ...,
        description="Unique identifier for the report"
    )
    generated_at: datetime = Field(
        ...,
        description="When the report was generated"
    )
    start_date: str = Field(
        ...,
        description="Start of the reporting period (YYYY-MM-DD)"
    )
    end_date: str = Field(
        ...,
        description="End of the reporting period (YYYY-MM-DD)"
    )
    organization_id: str = Field(
        ...,
        description="Organization the report is for"
    )
    team_id: Optional[str] = Field(
        default=None,
        description="Team the report is for"
    )
    total_cost: float = Field(
        default=0.0,
        description="Total cost for the period"
    )
    total_tokens: int = Field(
        default=0,
        description="Total tokens for the period"
    )
    total_requests: int = Field(
        default=0,
        description="Total requests for the period"
    )
    daily_breakdown: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Cost breakdown by day"
    )
    model_breakdown: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Cost breakdown by model"
    )
    team_breakdown: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Cost breakdown by team (org reports only)"
    )
    user_breakdown: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Cost breakdown by user"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "report_id": "report-abc-123",
                    "generated_at": "2024-01-16T00:00:00Z",
                    "start_date": "2024-01-01",
                    "end_date": "2024-01-15",
                    "organization_id": "org-123",
                    "team_id": None,
                    "total_cost": 1500.0,
                    "total_tokens": 3000000,
                    "total_requests": 15000,
                    "daily_breakdown": [
                        {"date": "2024-01-01", "cost": 100.0},
                        {"date": "2024-01-02", "cost": 110.0}
                    ],
                    "model_breakdown": [
                        {"model": "gpt-4", "cost": 1200.0},
                        {"model": "gpt-3.5-turbo", "cost": 300.0}
                    ],
                    "team_breakdown": [
                        {"team_id": "team-456", "cost": 800.0},
                        {"team_id": "team-789", "cost": 700.0}
                    ],
                    "user_breakdown": []
                }
            ]
        }
    }
