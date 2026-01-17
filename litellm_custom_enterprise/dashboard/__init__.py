"""
Dashboard Module

Provides dashboard metrics API and data export functionality for
the LiteLLM Custom Enterprise module.

This module includes:
- MetricsService: Aggregates usage metrics for dashboard visualizations
- DataExporter: Exports usage data in CSV and JSON formats
- REST API endpoints for dashboard functionality

Requirements: 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7
"""

from litellm_custom_enterprise.dashboard.metrics import (
    MetricsService,
    DataExporter,
)
from litellm_custom_enterprise.dashboard.endpoints import (
    router,
    init_dashboard_handlers,
)

__all__ = [
    "MetricsService",
    "DataExporter",
    "router",
    "init_dashboard_handlers",
]
