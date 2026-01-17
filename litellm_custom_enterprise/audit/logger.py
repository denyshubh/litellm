"""
Audit Logger

Comprehensive audit logging for administrative actions and security events.

Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7
"""

import logging
import uuid
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Request
from pydantic import BaseModel, Field

# Configure logging
logger = logging.getLogger(__name__)


class AuditAction(str, Enum):
    """Audit action types."""
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    ACCESS_DENIED = "access_denied"
    SECRET_ACCESS = "secret_access"
    BUDGET_EXCEEDED = "budget_exceeded"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"


class AuditLogEntry(BaseModel):
    """Audit log entry model."""
    id: str = Field(..., description="Unique identifier")
    timestamp: datetime = Field(..., description="When the action occurred")
    action: AuditAction = Field(..., description="Type of action")
    actor_id: str = Field(..., description="Who performed the action")
    actor_type: str = Field(..., description="Type of actor (user, system, api_key)")
    resource_type: str = Field(..., description="Type of resource affected")
    resource_id: str = Field(..., description="ID of resource affected")
    organization_id: Optional[str] = Field(None, description="Organization context")
    team_id: Optional[str] = Field(None, description="Team context")
    ip_address: Optional[str] = Field(None, description="Client IP address")
    user_agent: Optional[str] = Field(None, description="Client user agent")
    before_value: Optional[Dict[str, Any]] = Field(None, description="State before change")
    after_value: Optional[Dict[str, Any]] = Field(None, description="State after change")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class AuditLogger:
    """
    Comprehensive audit logging.
    
    This class provides:
    - Logging of administrative actions (create, update, delete)
    - Logging of authentication events
    - Logging of security violations
    - Sensitive field sanitization
    - Client IP extraction
    
    Requirements: 12.1, 12.2, 12.3, 12.4, 12.5
    
    Attributes:
        prisma_client: The Prisma client for database operations
    """
    
    # Fields to redact from audit logs
    SENSITIVE_FIELDS = {
        "password", "secret", "token", "api_key", "credential",
        "client_secret", "private_key", "access_token", "refresh_token"
    }
    
    def __init__(self, prisma_client: Any):
        """
        Initialize the AuditLogger.
        
        Args:
            prisma_client: The Prisma client for database operations.
        """
        self.prisma_client = prisma_client
    
    async def log(
        self,
        action: str,
        actor_id: str,
        actor_type: str,
        resource_type: str,
        resource_id: str,
        organization_id: Optional[str] = None,
        team_id: Optional[str] = None,
        before_value: Optional[Dict[str, Any]] = None,
        after_value: Optional[Dict[str, Any]] = None,
        request: Optional[Request] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> AuditLogEntry:
        """
        Log an auditable action.
        
        Requirements: 12.1, 12.4, 12.5
        
        Args:
            action: The action type (create, update, delete, etc.).
            actor_id: ID of the actor performing the action.
            actor_type: Type of actor (user, system, api_key).
            resource_type: Type of resource affected.
            resource_id: ID of the resource affected.
            organization_id: Organization context (optional).
            team_id: Team context (optional).
            before_value: State before the change (optional).
            after_value: State after the change (optional).
            request: FastAPI request for IP/user-agent extraction.
            metadata: Additional metadata (optional).
        
        Returns:
            The created AuditLogEntry.
        """
        # Parse action string to enum
        try:
            action_enum = AuditAction(action)
        except ValueError:
            action_enum = AuditAction.UPDATE  # Default fallback
        
        entry = AuditLogEntry(
            id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            action=action_enum,
            actor_id=actor_id,
            actor_type=actor_type,
            resource_type=resource_type,
            resource_id=resource_id,
            organization_id=organization_id,
            team_id=team_id,
            ip_address=self._get_client_ip(request) if request else None,
            user_agent=request.headers.get("user-agent") if request else None,
            before_value=self._sanitize_value(before_value),
            after_value=self._sanitize_value(after_value),
            metadata=metadata or {}
        )
        
        await self._persist_entry(entry)
        
        logger.debug(
            f"Audit log: {action} on {resource_type}:{resource_id} "
            f"by {actor_type}:{actor_id}"
        )
        
        return entry
    
    async def log_authentication(
        self,
        action: AuditAction,
        user_id: str,
        success: bool,
        request: Request,
        error_message: Optional[str] = None,
        organization_id: Optional[str] = None
    ) -> AuditLogEntry:
        """
        Log authentication event.
        
        Requirements: 12.2
        
        Args:
            action: The auth action (login, logout, login_failed).
            user_id: The user ID.
            success: Whether authentication was successful.
            request: The FastAPI request.
            error_message: Error message if failed.
            organization_id: Organization context.
        
        Returns:
            The created AuditLogEntry.
        """
        return await self.log(
            action=action.value,
            actor_id=user_id,
            actor_type="user",
            resource_type="session",
            resource_id=user_id,
            organization_id=organization_id,
            request=request,
            metadata={
                "success": success,
                "error_message": error_message
            }
        )
    
    async def log_secret_access(
        self,
        user_id: str,
        secret_name: str,
        organization_id: str,
        action: str,
        request: Optional[Request] = None
    ) -> AuditLogEntry:
        """
        Log secret access event.
        
        Requirements: 12.1
        
        Args:
            user_id: The user ID.
            secret_name: Name of the secret (not the value).
            organization_id: Organization context.
            action: The secret action (read, write, delete, rotate).
            request: The FastAPI request.
        
        Returns:
            The created AuditLogEntry.
        """
        return await self.log(
            action=AuditAction.SECRET_ACCESS.value,
            actor_id=user_id,
            actor_type="user",
            resource_type="secret",
            resource_id=secret_name,
            organization_id=organization_id,
            request=request,
            metadata={"secret_action": action}
        )
    
    async def log_security_violation(
        self,
        actor_id: str,
        actor_type: str,
        violation_type: str,
        resource_type: str,
        resource_id: str,
        organization_id: Optional[str] = None,
        request: Optional[Request] = None,
        details: Optional[Dict[str, Any]] = None
    ) -> AuditLogEntry:
        """
        Log security violation.
        
        Requirements: 12.3
        
        Args:
            actor_id: ID of the actor.
            actor_type: Type of actor.
            violation_type: Type of violation.
            resource_type: Type of resource.
            resource_id: ID of resource.
            organization_id: Organization context.
            request: The FastAPI request.
            details: Additional details.
        
        Returns:
            The created AuditLogEntry.
        """
        return await self.log(
            action=AuditAction.ACCESS_DENIED.value,
            actor_id=actor_id,
            actor_type=actor_type,
            resource_type=resource_type,
            resource_id=resource_id,
            organization_id=organization_id,
            request=request,
            metadata={
                "violation_type": violation_type,
                **(details or {})
            }
        )
    
    def _sanitize_value(self, value: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Remove sensitive fields from audit values.
        
        Requirements: 12.4
        
        Args:
            value: The value to sanitize.
        
        Returns:
            Sanitized value with sensitive fields redacted.
        """
        if value is None:
            return None
        
        sanitized = {}
        
        for key, val in value.items():
            key_lower = key.lower()
            
            # Check if key contains any sensitive field name
            if any(s in key_lower for s in self.SENSITIVE_FIELDS):
                sanitized[key] = "[REDACTED]"
            elif isinstance(val, dict):
                # Recursively sanitize nested dicts
                sanitized[key] = self._sanitize_value(val)
            elif isinstance(val, list):
                # Sanitize list items if they're dicts
                sanitized[key] = [
                    self._sanitize_value(item) if isinstance(item, dict) else item
                    for item in val
                ]
            else:
                sanitized[key] = val
        
        return sanitized
    
    def _get_client_ip(self, request: Request) -> Optional[str]:
        """
        Extract client IP from request.
        
        Args:
            request: The FastAPI request.
        
        Returns:
            Client IP address or None.
        """
        if request is None:
            return None
        
        # Check X-Forwarded-For header (for proxied requests)
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            # Take the first IP in the chain
            return forwarded.split(",")[0].strip()
        
        # Check X-Real-IP header
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip.strip()
        
        # Fall back to direct client
        if request.client:
            return request.client.host
        
        return None
    
    async def _persist_entry(self, entry: AuditLogEntry) -> None:
        """
        Persist audit entry to database.
        
        Args:
            entry: The audit log entry to persist.
        """
        try:
            # Try enterprise audit log table first
            try:
                await self.prisma_client.db.litellm_enterpriseauditlog.create(
                    data={
                        "id": entry.id,
                        "timestamp": entry.timestamp,
                        "action": entry.action.value,
                        "actor_id": entry.actor_id,
                        "actor_type": entry.actor_type,
                        "resource_type": entry.resource_type,
                        "resource_id": entry.resource_id,
                        "organization_id": entry.organization_id,
                        "team_id": entry.team_id,
                        "ip_address": entry.ip_address,
                        "user_agent": entry.user_agent,
                        "before_value": entry.before_value,
                        "after_value": entry.after_value,
                        "metadata": entry.metadata
                    }
                )
                return
            except Exception:
                pass
            
            # Fall back to standard audit log table
            await self.prisma_client.db.litellm_auditlog.create(
                data={
                    "id": entry.id,
                    "updated_at": entry.timestamp,
                    "changed_by": entry.actor_id,
                    "action": entry.action.value,
                    "table_name": entry.resource_type,
                    "object_id": entry.resource_id,
                    "before_value": entry.before_value,
                    "updated_values": entry.after_value
                }
            )
            
        except Exception as e:
            logger.exception(f"Failed to persist audit log entry: {e}")
            # Don't raise - audit logging should not break operations


class AuditQueryService:
    """
    Query service for audit logs.
    
    Requirements: 12.7
    
    Attributes:
        prisma_client: The Prisma client for database operations
    """
    
    def __init__(self, prisma_client: Any):
        """
        Initialize the AuditQueryService.
        
        Args:
            prisma_client: The Prisma client for database operations.
        """
        self.prisma_client = prisma_client
    
    async def query_logs(
        self,
        organization_id: Optional[str] = None,
        actor_id: Optional[str] = None,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 50
    ) -> Tuple[List[AuditLogEntry], int]:
        """
        Query audit logs with filters.
        
        Requirements: 12.7
        
        Args:
            organization_id: Filter by organization.
            actor_id: Filter by actor.
            action: Filter by action type.
            resource_type: Filter by resource type.
            start_date: Filter by start date.
            end_date: Filter by end date.
            page: Page number (1-indexed).
            page_size: Items per page.
        
        Returns:
            Tuple of (list of entries, total count).
        """
        where: Dict[str, Any] = {}
        
        if organization_id:
            where["organization_id"] = organization_id
        if actor_id:
            where["actor_id"] = actor_id
        if action:
            where["action"] = action
        if resource_type:
            where["resource_type"] = resource_type
        
        if start_date or end_date:
            where["timestamp"] = {}
            if start_date:
                where["timestamp"]["gte"] = start_date
            if end_date:
                where["timestamp"]["lte"] = end_date
        
        skip = (page - 1) * page_size
        
        try:
            # Try enterprise audit log table
            try:
                records = await self.prisma_client.db.litellm_enterpriseauditlog.find_many(
                    where=where if where else None,
                    skip=skip,
                    take=page_size,
                    order={"timestamp": "desc"}
                )
                
                count = await self.prisma_client.db.litellm_enterpriseauditlog.count(
                    where=where if where else None
                )
                
                entries = [
                    AuditLogEntry(
                        id=r.id,
                        timestamp=r.timestamp,
                        action=AuditAction(r.action),
                        actor_id=r.actor_id,
                        actor_type=r.actor_type,
                        resource_type=r.resource_type,
                        resource_id=r.resource_id,
                        organization_id=r.organization_id,
                        team_id=r.team_id,
                        ip_address=r.ip_address,
                        user_agent=r.user_agent,
                        before_value=r.before_value,
                        after_value=r.after_value,
                        metadata=r.metadata or {}
                    )
                    for r in records
                ]
                
                return entries, count
                
            except Exception:
                pass
            
            # Fall back to standard audit log
            std_where: Dict[str, Any] = {}
            if actor_id:
                std_where["changed_by"] = actor_id
            if action:
                std_where["action"] = action
            if resource_type:
                std_where["table_name"] = resource_type
            
            if start_date or end_date:
                std_where["updated_at"] = {}
                if start_date:
                    std_where["updated_at"]["gte"] = start_date
                if end_date:
                    std_where["updated_at"]["lte"] = end_date
            
            records = await self.prisma_client.db.litellm_auditlog.find_many(
                where=std_where if std_where else None,
                skip=skip,
                take=page_size,
                order={"updated_at": "desc"}
            )
            
            count = await self.prisma_client.db.litellm_auditlog.count(
                where=std_where if std_where else None
            )
            
            entries = [
                AuditLogEntry(
                    id=r.id,
                    timestamp=r.updated_at,
                    action=AuditAction(r.action) if r.action in [a.value for a in AuditAction] else AuditAction.UPDATE,
                    actor_id=r.changed_by or "unknown",
                    actor_type="user",
                    resource_type=r.table_name or "unknown",
                    resource_id=r.object_id or "unknown",
                    before_value=r.before_value,
                    after_value=r.updated_values,
                    metadata={}
                )
                for r in records
            ]
            
            return entries, count
            
        except Exception as e:
            logger.exception(f"Failed to query audit logs: {e}")
            return [], 0
    
    async def get_entry(self, entry_id: str) -> Optional[AuditLogEntry]:
        """
        Get a single audit log entry by ID.
        
        Args:
            entry_id: The entry ID.
        
        Returns:
            The AuditLogEntry if found, None otherwise.
        """
        try:
            # Try enterprise table
            try:
                record = await self.prisma_client.db.litellm_enterpriseauditlog.find_unique(
                    where={"id": entry_id}
                )
                
                if record:
                    return AuditLogEntry(
                        id=record.id,
                        timestamp=record.timestamp,
                        action=AuditAction(record.action),
                        actor_id=record.actor_id,
                        actor_type=record.actor_type,
                        resource_type=record.resource_type,
                        resource_id=record.resource_id,
                        organization_id=record.organization_id,
                        team_id=record.team_id,
                        ip_address=record.ip_address,
                        user_agent=record.user_agent,
                        before_value=record.before_value,
                        after_value=record.after_value,
                        metadata=record.metadata or {}
                    )
            except Exception:
                pass
            
            # Try standard table
            record = await self.prisma_client.db.litellm_auditlog.find_unique(
                where={"id": entry_id}
            )
            
            if record:
                return AuditLogEntry(
                    id=record.id,
                    timestamp=record.updated_at,
                    action=AuditAction(record.action) if record.action in [a.value for a in AuditAction] else AuditAction.UPDATE,
                    actor_id=record.changed_by or "unknown",
                    actor_type="user",
                    resource_type=record.table_name or "unknown",
                    resource_id=record.object_id or "unknown",
                    before_value=record.before_value,
                    after_value=record.updated_values,
                    metadata={}
                )
            
            return None
            
        except Exception as e:
            logger.exception(f"Failed to get audit log entry: {e}")
            return None


class AuditRetentionHandler:
    """
    Handles audit log retention policies.
    
    Requirements: 12.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        default_retention_days: Default retention period in days
    """
    
    def __init__(
        self,
        prisma_client: Any,
        default_retention_days: int = 90
    ):
        """
        Initialize the AuditRetentionHandler.
        
        Args:
            prisma_client: The Prisma client for database operations.
            default_retention_days: Default retention period in days.
        """
        self.prisma_client = prisma_client
        self.default_retention_days = default_retention_days
    
    async def cleanup_old_entries(
        self,
        retention_days: Optional[int] = None,
        organization_id: Optional[str] = None
    ) -> int:
        """
        Clean up audit log entries older than retention period.
        
        Requirements: 12.6
        
        Args:
            retention_days: Retention period in days (uses default if not specified).
            organization_id: Limit cleanup to specific organization.
        
        Returns:
            Number of entries deleted.
        """
        days = retention_days or self.default_retention_days
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        where: Dict[str, Any] = {
            "timestamp": {"lt": cutoff_date}
        }
        
        if organization_id:
            where["organization_id"] = organization_id
        
        try:
            # Try enterprise table
            try:
                result = await self.prisma_client.db.litellm_enterpriseauditlog.delete_many(
                    where=where
                )
                deleted = result.count if hasattr(result, "count") else result
                logger.info(f"Cleaned up {deleted} audit log entries older than {days} days")
                return deleted
            except Exception:
                pass
            
            # Try standard table
            std_where: Dict[str, Any] = {
                "updated_at": {"lt": cutoff_date}
            }
            
            result = await self.prisma_client.db.litellm_auditlog.delete_many(
                where=std_where
            )
            deleted = result.count if hasattr(result, "count") else result
            logger.info(f"Cleaned up {deleted} audit log entries older than {days} days")
            return deleted
            
        except Exception as e:
            logger.exception(f"Failed to cleanup audit logs: {e}")
            return 0
