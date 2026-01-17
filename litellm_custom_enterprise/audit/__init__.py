"""
Audit Module

Comprehensive audit logging for administrative actions and security events.

Components:
- AuditLogger: Main audit logging class
- AuditQueryService: Query service for audit logs
- AuditRetentionHandler: Handles audit log retention policies
- AuditAction: Enum of audit action types
- AuditLogEntry: Pydantic model for audit entries

Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7
"""

from litellm_custom_enterprise.audit.logger import (
    AuditAction,
    AuditLogEntry,
    AuditLogger,
    AuditQueryService,
    AuditRetentionHandler,
)
from litellm_custom_enterprise.audit.endpoints import (
    router,
    init_audit_handlers,
)

__all__ = [
    # Core classes
    "AuditLogger",
    "AuditQueryService",
    "AuditRetentionHandler",
    # Types
    "AuditAction",
    "AuditLogEntry",
    # Endpoints
    "router",
    "init_audit_handlers",
]
