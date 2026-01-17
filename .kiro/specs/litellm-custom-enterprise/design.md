# Design Document: LiteLLM Custom Enterprise Module

## Overview

This document describes the technical design for `litellm_custom_enterprise`, a custom enterprise module that extends the open-source LiteLLM proxy with multi-tenant enterprise features. The module integrates with the existing LiteLLM proxy architecture through middleware injection, custom callbacks, and extended API endpoints.

The design follows LiteLLM's existing patterns for authentication, database access, and API structure while adding enterprise-grade capabilities for multi-tenancy, SSO, cost management, and security.

## Architecture

### High-Level Architecture

```mermaid
graph TB
    subgraph "Client Layer"
        UI[Dashboard UI]
        API[API Clients]
    end

    subgraph "LiteLLM Proxy"
        PS[Proxy Server]
        AUTH[Auth Module]
        ROUTER[LLM Router]
    end

    subgraph "Custom Enterprise Module"
        TM[Tenant Middleware]
        SSO[Entra SSO Handler]
        CT[Cost Tracker]
        BM[Budget Manager]
        RL[Rate Limiter]
        AL[Audit Logger]
        SM[Secret Manager]
        DA[Dashboard API]
    end

    subgraph "Data Layer"
        PG[(PostgreSQL)]
        REDIS[(Redis)]
        AWS[AWS Secrets Manager]
        VAULT[HashiCorp Vault]
    end

    UI --> PS
    API --> PS
    PS --> TM
    TM --> AUTH
    TM --> SSO
    PS --> CT
    PS --> BM
    PS --> RL
    PS --> AL
    PS --> DA
    SM --> AWS
    SM --> VAULT
    CT --> PG
    BM --> PG
    AL --> PG
    RL --> REDIS
    TM --> PG

```

### Module Integration Pattern

The enterprise module integrates with LiteLLM proxy through:

1. **FastAPI Router Registration**: Custom routers added to the main FastAPI app
2. **Middleware Injection**: Tenant isolation middleware added to request pipeline
3. **Callback Registration**: Custom callbacks for usage tracking and audit logging
4. **Database Extensions**: Prisma schema extensions with migrations

```mermaid
sequenceDiagram
    participant Client
    participant Proxy as LiteLLM Proxy
    participant TM as Tenant Middleware
    participant Auth as Auth Handler
    participant SSO as Entra SSO
    participant Router as LLM Router
    participant CT as Cost Tracker
    participant AL as Audit Logger

    Client->>Proxy: API Request
    Proxy->>TM: Process Request
    TM->>Auth: Validate Token
    Auth->>SSO: Validate JWT (if Entra)
    SSO-->>Auth: User + Groups
    Auth-->>TM: UserAPIKeyAuth
    TM->>TM: Extract Tenant Context
    TM->>TM: Validate Tenant Access
    TM-->>Proxy: Enriched Request
    Proxy->>Router: Route to LLM
    Router-->>Proxy: LLM Response
    Proxy->>CT: Track Usage
    Proxy->>AL: Log Action
    Proxy-->>Client: Response
```

## Components and Interfaces

### 1. Multi-Tenant Module (`multi_tenant/`)

#### TenantContext Model

```python
from pydantic import BaseModel
from typing import Optional, List
from enum import Enum

class TenantRole(str, Enum):
    ORG_ADMIN = "org_admin"
    TEAM_ADMIN = "team_admin"
    TEAM_MEMBER = "team_member"

class TenantContext(BaseModel):
    """Context extracted from authenticated request"""
    organization_id: str
    team_id: Optional[str] = None
    user_id: str
    role: TenantRole
    ad_groups: List[str] = []
    
class OrganizationSettings(BaseModel):
    """Per-organization configuration"""
    organization_id: str
    entra_tenant_id: Optional[str] = None
    entra_client_id: Optional[str] = None
    ad_group_mappings: dict = {}  # AD group -> role/team mapping
    default_team_id: Optional[str] = None
    allowed_models: List[str] = []
    secret_manager_type: Optional[str] = None  # "aws" or "vault"
    secret_manager_config: dict = {}
```

#### TenantMiddleware

```python
from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from typing import Optional

class TenantMiddleware(BaseHTTPMiddleware):
    """Middleware for tenant isolation and context injection"""
    
    async def dispatch(self, request: Request, call_next):
        # Extract tenant context from authenticated user
        user_auth = getattr(request.state, "user_api_key_dict", None)
        
        if user_auth is None:
            return await call_next(request)
        
        # Build tenant context
        tenant_context = await self._build_tenant_context(user_auth)
        
        # Inject into request state
        request.state.tenant_context = tenant_context
        
        # Validate tenant access for the requested resource
        await self._validate_tenant_access(request, tenant_context)
        
        response = await call_next(request)
        return response
    
    async def _build_tenant_context(
        self, 
        user_auth: UserAPIKeyAuth
    ) -> TenantContext:
        """Build tenant context from user authentication"""
        pass
    
    async def _validate_tenant_access(
        self, 
        request: Request, 
        context: TenantContext
    ) -> None:
        """Validate user has access to requested tenant resources"""
        pass
```

#### OrganizationManager

```python
from typing import List, Optional
from litellm.proxy.utils import PrismaClient

class OrganizationManager:
    """CRUD operations for organizations"""
    
    def __init__(self, prisma_client: PrismaClient):
        self.prisma_client = prisma_client
    
    async def create_organization(
        self,
        alias: str,
        budget_config: dict,
        models: List[str],
        metadata: dict,
        created_by: str
    ) -> LiteLLM_OrganizationTable:
        """Create a new organization with budget"""
        pass
    
    async def get_organization(
        self, 
        organization_id: str
    ) -> Optional[LiteLLM_OrganizationTable]:
        """Get organization by ID"""
        pass
    
    async def update_organization(
        self,
        organization_id: str,
        updates: dict,
        updated_by: str
    ) -> LiteLLM_OrganizationTable:
        """Update organization settings"""
        pass
    
    async def delete_organization(
        self,
        organization_id: str,
        deleted_by: str
    ) -> None:
        """Delete organization and cascade to teams/users"""
        pass
    
    async def list_organizations(
        self,
        filters: dict = None
    ) -> List[LiteLLM_OrganizationTable]:
        """List organizations with optional filters"""
        pass
```

### 2. Authentication Module (`auth/`)

#### EntraSSO Handler

```python
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
import jwt
from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler

class EntraTokenClaims(BaseModel):
    """Claims extracted from Entra ID JWT"""
    sub: str  # Subject (user ID)
    oid: str  # Object ID
    email: Optional[str] = None
    name: Optional[str] = None
    preferred_username: Optional[str] = None
    groups: List[str] = []  # AD group IDs
    roles: List[str] = []  # App roles
    tid: str  # Tenant ID
    aud: str  # Audience (client ID)
    iss: str  # Issuer
    exp: int  # Expiration
    iat: int  # Issued at

class EntraSSOHandler:
    """Microsoft Entra ID SSO authentication handler"""
    
    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        client_secret: Optional[str] = None,
        jwks_uri: Optional[str] = None
    ):
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.jwks_uri = jwks_uri or f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
        self._jwks_cache: Dict[str, Any] = {}
        self._http_handler = AsyncHTTPHandler()
    
    async def validate_token(self, token: str) -> EntraTokenClaims:
        """Validate JWT token and extract claims"""
        # Fetch JWKS if not cached
        jwks = await self._get_jwks()
        
        # Decode and validate token
        header = jwt.get_unverified_header(token)
        key = self._get_signing_key(jwks, header["kid"])
        
        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            audience=self.client_id,
            issuer=f"https://login.microsoftonline.com/{self.tenant_id}/v2.0"
        )
        
        return EntraTokenClaims(**payload)
    
    async def _get_jwks(self) -> dict:
        """Fetch and cache JWKS from Entra ID"""
        pass
    
    def _get_signing_key(self, jwks: dict, kid: str) -> Any:
        """Get signing key from JWKS by key ID"""
        pass
    
    async def get_authorization_url(
        self,
        redirect_uri: str,
        state: str,
        scope: List[str] = None
    ) -> str:
        """Generate OAuth2 authorization URL"""
        pass
    
    async def exchange_code_for_token(
        self,
        code: str,
        redirect_uri: str
    ) -> dict:
        """Exchange authorization code for tokens"""
        pass

class ADGroupMapper:
    """Maps Azure AD groups to internal roles and teams"""
    
    def __init__(self, prisma_client: PrismaClient):
        self.prisma_client = prisma_client
    
    async def get_role_for_groups(
        self,
        organization_id: str,
        ad_groups: List[str]
    ) -> Optional[TenantRole]:
        """Determine role based on AD group membership"""
        # Load organization's group mappings
        org_settings = await self._get_org_settings(organization_id)
        
        # Check group mappings in priority order
        for group_id in ad_groups:
            if group_id in org_settings.ad_group_mappings:
                mapping = org_settings.ad_group_mappings[group_id]
                if "role" in mapping:
                    return TenantRole(mapping["role"])
        
        return None
    
    async def get_teams_for_groups(
        self,
        organization_id: str,
        ad_groups: List[str]
    ) -> List[str]:
        """Get team IDs based on AD group membership"""
        pass
    
    async def sync_user_memberships(
        self,
        user_id: str,
        organization_id: str,
        ad_groups: List[str]
    ) -> None:
        """Sync user's team memberships based on AD groups"""
        pass
```

#### RBAC Manager

```python
from typing import List, Set
from enum import Enum

class Permission(str, Enum):
    # Organization permissions
    ORG_READ = "org:read"
    ORG_WRITE = "org:write"
    ORG_DELETE = "org:delete"
    ORG_MANAGE_MEMBERS = "org:manage_members"
    
    # Team permissions
    TEAM_READ = "team:read"
    TEAM_WRITE = "team:write"
    TEAM_DELETE = "team:delete"
    TEAM_MANAGE_MEMBERS = "team:manage_members"
    
    # Key permissions
    KEY_CREATE = "key:create"
    KEY_READ = "key:read"
    KEY_DELETE = "key:delete"
    
    # Budget permissions
    BUDGET_READ = "budget:read"
    BUDGET_WRITE = "budget:write"
    
    # Audit permissions
    AUDIT_READ = "audit:read"
    
    # Secret permissions
    SECRET_READ = "secret:read"
    SECRET_WRITE = "secret:write"

ROLE_PERMISSIONS: Dict[TenantRole, Set[Permission]] = {
    TenantRole.ORG_ADMIN: {
        Permission.ORG_READ, Permission.ORG_WRITE, Permission.ORG_MANAGE_MEMBERS,
        Permission.TEAM_READ, Permission.TEAM_WRITE, Permission.TEAM_DELETE,
        Permission.TEAM_MANAGE_MEMBERS, Permission.KEY_CREATE, Permission.KEY_READ,
        Permission.KEY_DELETE, Permission.BUDGET_READ, Permission.BUDGET_WRITE,
        Permission.AUDIT_READ, Permission.SECRET_READ, Permission.SECRET_WRITE
    },
    TenantRole.TEAM_ADMIN: {
        Permission.TEAM_READ, Permission.TEAM_WRITE, Permission.TEAM_MANAGE_MEMBERS,
        Permission.KEY_CREATE, Permission.KEY_READ, Permission.KEY_DELETE,
        Permission.BUDGET_READ
    },
    TenantRole.TEAM_MEMBER: {
        Permission.TEAM_READ, Permission.KEY_CREATE, Permission.KEY_READ,
        Permission.BUDGET_READ
    }
}

class RBACManager:
    """Role-based access control manager"""
    
    def has_permission(
        self,
        role: TenantRole,
        permission: Permission
    ) -> bool:
        """Check if role has specific permission"""
        return permission in ROLE_PERMISSIONS.get(role, set())
    
    def get_permissions(self, role: TenantRole) -> Set[Permission]:
        """Get all permissions for a role"""
        return ROLE_PERMISSIONS.get(role, set())
    
    def check_resource_access(
        self,
        tenant_context: TenantContext,
        resource_type: str,
        resource_id: str,
        action: str
    ) -> bool:
        """Check if user can perform action on resource"""
        pass
```

### 3. Billing Module (`billing/`)

#### Cost Tracker

```python
from typing import Optional, Dict, Any
from datetime import datetime
from decimal import Decimal
from litellm.integrations.custom_logger import CustomLogger

class CostTracker(CustomLogger):
    """Tracks usage costs at multiple entity levels"""
    
    def __init__(self, prisma_client: PrismaClient):
        self.prisma_client = prisma_client
    
    async def async_log_success_event(
        self,
        kwargs: dict,
        response_obj: Any,
        start_time: datetime,
        end_time: datetime
    ):
        """Log successful request with cost attribution"""
        # Extract cost from response
        cost = self._calculate_cost(kwargs, response_obj)
        
        # Extract entity IDs from kwargs
        organization_id = kwargs.get("litellm_params", {}).get("organization_id")
        team_id = kwargs.get("litellm_params", {}).get("team_id")
        user_id = kwargs.get("litellm_params", {}).get("user_id")
        api_key = kwargs.get("litellm_params", {}).get("api_key")
        
        # Record cost at each level
        await self._record_cost(
            organization_id=organization_id,
            team_id=team_id,
            user_id=user_id,
            api_key=api_key,
            cost=cost,
            model=kwargs.get("model"),
            tokens=self._extract_tokens(response_obj),
            timestamp=end_time
        )
    
    def _calculate_cost(
        self,
        kwargs: dict,
        response_obj: Any
    ) -> Decimal:
        """Calculate cost based on token usage and model pricing"""
        pass
    
    def _extract_tokens(self, response_obj: Any) -> Dict[str, int]:
        """Extract token counts from response"""
        pass
    
    async def _record_cost(
        self,
        organization_id: Optional[str],
        team_id: Optional[str],
        user_id: Optional[str],
        api_key: Optional[str],
        cost: Decimal,
        model: str,
        tokens: Dict[str, int],
        timestamp: datetime
    ):
        """Record cost to daily spend tables"""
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
        
        # Update user daily spend
        if user_id:
            await self._upsert_daily_spend(
                table="litellm_dailyuserspend",
                entity_field="user_id",
                entity_id=user_id,
                date=date_str,
                cost=cost,
                tokens=tokens,
                model=model,
                api_key=api_key
            )

class CostAggregator:
    """Aggregates cost data for reporting"""
    
    def __init__(self, prisma_client: PrismaClient):
        self.prisma_client = prisma_client
    
    async def get_organization_costs(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        group_by: str = "day"  # day, week, month
    ) -> List[Dict[str, Any]]:
        """Get aggregated costs for organization"""
        pass
    
    async def get_team_costs(
        self,
        team_id: str,
        start_date: str,
        end_date: str,
        group_by: str = "day"
    ) -> List[Dict[str, Any]]:
        """Get aggregated costs for team"""
        pass
    
    async def get_model_breakdown(
        self,
        organization_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """Get cost breakdown by model"""
        pass
```

#### Budget Manager

```python
from typing import Optional, Tuple
from enum import Enum
from datetime import datetime, timedelta

class BudgetPeriod(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"

class BudgetStatus(str, Enum):
    OK = "ok"
    SOFT_LIMIT_REACHED = "soft_limit_reached"
    HARD_LIMIT_REACHED = "hard_limit_reached"

class BudgetCheckResult(BaseModel):
    status: BudgetStatus
    current_spend: float
    budget_limit: float
    remaining: float
    reset_at: Optional[datetime] = None

class BudgetManager:
    """Manages budget limits and enforcement"""
    
    def __init__(
        self,
        prisma_client: PrismaClient,
        alert_callback: Optional[callable] = None
    ):
        self.prisma_client = prisma_client
        self.alert_callback = alert_callback
    
    async def check_budget(
        self,
        entity_type: str,  # organization, team, user, key
        entity_id: str
    ) -> BudgetCheckResult:
        """Check budget status for entity"""
        # Get budget configuration
        budget_config = await self._get_budget_config(entity_type, entity_id)
        
        if budget_config is None:
            return BudgetCheckResult(
                status=BudgetStatus.OK,
                current_spend=0,
                budget_limit=float("inf"),
                remaining=float("inf")
            )
        
        # Get current spend for budget period
        current_spend = await self._get_current_spend(
            entity_type, entity_id, budget_config
        )
        
        # Determine status
        if budget_config.max_budget and current_spend >= budget_config.max_budget:
            status = BudgetStatus.HARD_LIMIT_REACHED
        elif budget_config.soft_budget and current_spend >= budget_config.soft_budget:
            status = BudgetStatus.SOFT_LIMIT_REACHED
        else:
            status = BudgetStatus.OK
        
        return BudgetCheckResult(
            status=status,
            current_spend=current_spend,
            budget_limit=budget_config.max_budget or float("inf"),
            remaining=max(0, (budget_config.max_budget or float("inf")) - current_spend),
            reset_at=budget_config.budget_reset_at
        )
    
    async def enforce_budget(
        self,
        entity_type: str,
        entity_id: str
    ) -> Tuple[bool, Optional[str]]:
        """Enforce budget limit, returns (allowed, error_message)"""
        result = await self.check_budget(entity_type, entity_id)
        
        if result.status == BudgetStatus.HARD_LIMIT_REACHED:
            return False, f"Budget limit exceeded. Limit: {result.budget_limit}, Spent: {result.current_spend}"
        
        if result.status == BudgetStatus.SOFT_LIMIT_REACHED:
            # Send alert but allow request
            await self._send_soft_limit_alert(entity_type, entity_id, result)
        
        return True, None
    
    async def set_budget(
        self,
        entity_type: str,
        entity_id: str,
        max_budget: Optional[float] = None,
        soft_budget: Optional[float] = None,
        budget_duration: Optional[str] = None
    ) -> None:
        """Set budget configuration for entity"""
        pass
    
    async def _get_budget_config(
        self,
        entity_type: str,
        entity_id: str
    ) -> Optional[LiteLLM_BudgetTable]:
        """Get budget configuration for entity"""
        pass
    
    async def _get_current_spend(
        self,
        entity_type: str,
        entity_id: str,
        budget_config: LiteLLM_BudgetTable
    ) -> float:
        """Get current spend within budget period"""
        pass
    
    async def _send_soft_limit_alert(
        self,
        entity_type: str,
        entity_id: str,
        result: BudgetCheckResult
    ) -> None:
        """Send alert when soft limit is reached"""
        if self.alert_callback:
            await self.alert_callback(
                alert_type="budget_soft_limit",
                entity_type=entity_type,
                entity_id=entity_id,
                current_spend=result.current_spend,
                budget_limit=result.budget_limit
            )
```

### 4. Rate Limiting Module (`rate_limiting/`)

#### Rate Limiter

```python
from typing import Optional, Tuple, Dict
from datetime import datetime
import redis.asyncio as redis

class RateLimitConfig(BaseModel):
    """Rate limit configuration"""
    rpm_limit: Optional[int] = None  # Requests per minute
    tpm_limit: Optional[int] = None  # Tokens per minute
    window_seconds: int = 60  # Sliding window size

class RateLimitResult(BaseModel):
    """Result of rate limit check"""
    allowed: bool
    limit: int
    remaining: int
    reset_at: int  # Unix timestamp
    retry_after: Optional[int] = None  # Seconds until retry

class RateLimiter:
    """Distributed rate limiter using Redis sliding window"""
    
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
    
    async def check_rate_limit(
        self,
        entity_type: str,  # organization, team, user, key
        entity_id: str,
        limit_type: str,  # rpm, tpm
        increment: int = 1
    ) -> RateLimitResult:
        """Check and increment rate limit counter"""
        key = f"ratelimit:{entity_type}:{entity_id}:{limit_type}"
        
        # Get limit configuration
        config = await self._get_limit_config(entity_type, entity_id)
        limit = getattr(config, f"{limit_type}_limit", None)
        
        if limit is None:
            return RateLimitResult(
                allowed=True,
                limit=0,
                remaining=0,
                reset_at=0
            )
        
        # Sliding window rate limiting
        now = datetime.utcnow().timestamp()
        window_start = now - config.window_seconds
        
        # Use Redis pipeline for atomic operations
        async with self.redis.pipeline() as pipe:
            # Remove old entries
            pipe.zremrangebyscore(key, 0, window_start)
            # Add current request
            pipe.zadd(key, {f"{now}:{increment}": now})
            # Count requests in window
            pipe.zcard(key)
            # Set expiry
            pipe.expire(key, config.window_seconds * 2)
            
            results = await pipe.execute()
            current_count = results[2]
        
        # Calculate actual usage (sum of increments for TPM)
        if limit_type == "tpm":
            current_count = await self._sum_window_values(key, window_start)
        
        allowed = current_count <= limit
        remaining = max(0, limit - current_count)
        reset_at = int(now + config.window_seconds)
        
        return RateLimitResult(
            allowed=allowed,
            limit=limit,
            remaining=remaining,
            reset_at=reset_at,
            retry_after=config.window_seconds if not allowed else None
        )
    
    async def _get_limit_config(
        self,
        entity_type: str,
        entity_id: str
    ) -> RateLimitConfig:
        """Get rate limit configuration for entity"""
        pass
    
    async def _sum_window_values(
        self,
        key: str,
        window_start: float
    ) -> int:
        """Sum values in sliding window (for TPM)"""
        pass
    
    def get_rate_limit_headers(
        self,
        result: RateLimitResult,
        limit_type: str
    ) -> Dict[str, str]:
        """Generate rate limit headers for response"""
        prefix = f"X-RateLimit-{limit_type.upper()}"
        headers = {
            f"{prefix}-Limit": str(result.limit),
            f"{prefix}-Remaining": str(result.remaining),
            f"{prefix}-Reset": str(result.reset_at)
        }
        if result.retry_after:
            headers["Retry-After"] = str(result.retry_after)
        return headers

class RateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware for rate limit enforcement"""
    
    def __init__(self, app, rate_limiter: RateLimiter):
        super().__init__(app)
        self.rate_limiter = rate_limiter
    
    async def dispatch(self, request: Request, call_next):
        tenant_context = getattr(request.state, "tenant_context", None)
        
        if tenant_context is None:
            return await call_next(request)
        
        # Check rate limits at each level
        for entity_type, entity_id in [
            ("organization", tenant_context.organization_id),
            ("team", tenant_context.team_id),
            ("user", tenant_context.user_id)
        ]:
            if entity_id:
                result = await self.rate_limiter.check_rate_limit(
                    entity_type, entity_id, "rpm"
                )
                if not result.allowed:
                    return JSONResponse(
                        status_code=429,
                        content={"error": "Rate limit exceeded"},
                        headers=self.rate_limiter.get_rate_limit_headers(result, "rpm")
                    )
        
        response = await call_next(request)
        return response
```

### 5. Audit Module (`audit/`)

#### Audit Logger

```python
from typing import Optional, Any, Dict
from datetime import datetime
from enum import Enum

class AuditAction(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    LOGIN = "login"
    LOGOUT = "logout"
    LOGIN_FAILED = "login_failed"
    ACCESS_DENIED = "access_denied"
    SECRET_ACCESS = "secret_access"
    BUDGET_EXCEEDED = "budget_exceeded"

class AuditLogEntry(BaseModel):
    """Audit log entry"""
    id: str
    timestamp: datetime
    action: AuditAction
    actor_id: str
    actor_type: str  # user, system, api_key
    resource_type: str
    resource_id: str
    organization_id: Optional[str] = None
    team_id: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    before_value: Optional[Dict[str, Any]] = None
    after_value: Optional[Dict[str, Any]] = None
    metadata: Dict[str, Any] = {}

class AuditLogger:
    """Comprehensive audit logging"""
    
    def __init__(self, prisma_client: PrismaClient):
        self.prisma_client = prisma_client
    
    async def log(
        self,
        action: AuditAction,
        actor_id: str,
        actor_type: str,
        resource_type: str,
        resource_id: str,
        organization_id: Optional[str] = None,
        team_id: Optional[str] = None,
        before_value: Optional[dict] = None,
        after_value: Optional[dict] = None,
        request: Optional[Request] = None,
        metadata: dict = None
    ) -> AuditLogEntry:
        """Log an auditable action"""
        entry = AuditLogEntry(
            id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            action=action,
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
        return entry
    
    async def log_authentication(
        self,
        action: AuditAction,
        user_id: str,
        success: bool,
        request: Request,
        error_message: Optional[str] = None
    ) -> AuditLogEntry:
        """Log authentication event"""
        return await self.log(
            action=action,
            actor_id=user_id,
            actor_type="user",
            resource_type="session",
            resource_id=user_id,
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
        action: str,  # read, write, delete
        request: Optional[Request] = None
    ) -> AuditLogEntry:
        """Log secret access event"""
        return await self.log(
            action=AuditAction.SECRET_ACCESS,
            actor_id=user_id,
            actor_type="user",
            resource_type="secret",
            resource_id=secret_name,
            organization_id=organization_id,
            request=request,
            metadata={"secret_action": action}
        )
    
    def _sanitize_value(self, value: Optional[dict]) -> Optional[dict]:
        """Remove sensitive fields from audit values"""
        if value is None:
            return None
        
        sensitive_fields = {"password", "secret", "token", "api_key", "credential"}
        sanitized = {}
        
        for key, val in value.items():
            if any(s in key.lower() for s in sensitive_fields):
                sanitized[key] = "[REDACTED]"
            else:
                sanitized[key] = val
        
        return sanitized
    
    def _get_client_ip(self, request: Request) -> Optional[str]:
        """Extract client IP from request"""
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else None
    
    async def _persist_entry(self, entry: AuditLogEntry) -> None:
        """Persist audit entry to database"""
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

class AuditQueryService:
    """Query service for audit logs"""
    
    def __init__(self, prisma_client: PrismaClient):
        self.prisma_client = prisma_client
    
    async def query_logs(
        self,
        organization_id: Optional[str] = None,
        actor_id: Optional[str] = None,
        action: Optional[AuditAction] = None,
        resource_type: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 50
    ) -> Tuple[List[AuditLogEntry], int]:
        """Query audit logs with filters"""
        pass
```

### 6. Secret Management Module (`secrets/`)

#### Base Secret Manager Interface

```python
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List

class TenantSecretManager(ABC):
    """Abstract base for tenant-aware secret management"""
    
    @abstractmethod
    async def read_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> Optional[str]:
        """Read a secret for an organization"""
        pass
    
    @abstractmethod
    async def write_secret(
        self,
        organization_id: str,
        secret_name: str,
        secret_value: str,
        metadata: Optional[dict] = None
    ) -> Dict[str, Any]:
        """Write a secret for an organization"""
        pass
    
    @abstractmethod
    async def delete_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> None:
        """Delete a secret for an organization"""
        pass
    
    @abstractmethod
    async def list_secrets(
        self,
        organization_id: str
    ) -> List[Dict[str, Any]]:
        """List secrets for an organization (metadata only)"""
        pass
    
    @abstractmethod
    async def rotate_secret(
        self,
        organization_id: str,
        secret_name: str,
        new_value: str
    ) -> Dict[str, Any]:
        """Rotate a secret value"""
        pass
```

#### AWS Secrets Manager Integration

```python
from litellm.secret_managers.base_secret_manager import BaseSecretManager
from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler

class AWSSecretsManagerTenant(TenantSecretManager):
    """AWS Secrets Manager with tenant isolation"""
    
    def __init__(
        self,
        region_name: str,
        prefix: str = "litellm/enterprise",
        role_arn: Optional[str] = None
    ):
        self.region_name = region_name
        self.prefix = prefix
        self.role_arn = role_arn
        self._http_handler = AsyncHTTPHandler()
    
    def _get_secret_path(self, organization_id: str, secret_name: str) -> str:
        """Generate tenant-isolated secret path"""
        return f"{self.prefix}/{organization_id}/{secret_name}"
    
    async def read_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> Optional[str]:
        """Read secret from AWS Secrets Manager"""
        secret_path = self._get_secret_path(organization_id, secret_name)
        
        # Use AWS SDK or HTTP API to read secret
        endpoint_url, headers, body = self._prepare_request(
            action="GetSecretValue",
            secret_name=secret_path
        )
        
        response = await self._http_handler.post(
            url=endpoint_url,
            headers=headers,
            data=body
        )
        
        if response.status_code == 200:
            return response.json().get("SecretString")
        return None
    
    async def write_secret(
        self,
        organization_id: str,
        secret_name: str,
        secret_value: str,
        metadata: Optional[dict] = None
    ) -> Dict[str, Any]:
        """Write secret to AWS Secrets Manager"""
        secret_path = self._get_secret_path(organization_id, secret_name)
        
        # Check if secret exists
        existing = await self.read_secret(organization_id, secret_name)
        
        if existing:
            # Update existing secret
            return await self._update_secret(secret_path, secret_value)
        else:
            # Create new secret
            return await self._create_secret(
                secret_path, secret_value, metadata
            )
    
    async def rotate_secret(
        self,
        organization_id: str,
        secret_name: str,
        new_value: str
    ) -> Dict[str, Any]:
        """Rotate secret with version tracking"""
        secret_path = self._get_secret_path(organization_id, secret_name)
        
        # AWS Secrets Manager handles versioning automatically
        return await self._update_secret(secret_path, new_value)
    
    async def _prepare_request(
        self,
        action: str,
        secret_name: str,
        **kwargs
    ) -> Tuple[str, dict, bytes]:
        """Prepare AWS API request with SigV4 signing"""
        pass
```

#### HashiCorp Vault Integration

```python
class HashiCorpVaultTenant(TenantSecretManager):
    """HashiCorp Vault with tenant isolation"""
    
    def __init__(
        self,
        vault_addr: str,
        auth_method: str = "token",  # token, approle
        mount_point: str = "secret",
        namespace: Optional[str] = None,
        token: Optional[str] = None,
        role_id: Optional[str] = None,
        secret_id: Optional[str] = None
    ):
        self.vault_addr = vault_addr
        self.auth_method = auth_method
        self.mount_point = mount_point
        self.namespace = namespace
        self._token = token
        self._role_id = role_id
        self._secret_id = secret_id
        self._http_handler = AsyncHTTPHandler()
    
    def _get_secret_path(self, organization_id: str, secret_name: str) -> str:
        """Generate tenant-isolated secret path"""
        return f"{self.mount_point}/data/organizations/{organization_id}/{secret_name}"
    
    async def _get_token(self) -> str:
        """Get or refresh Vault token"""
        if self._token:
            return self._token
        
        if self.auth_method == "approle":
            return await self._authenticate_approle()
        
        raise ValueError("No authentication method configured")
    
    async def _authenticate_approle(self) -> str:
        """Authenticate using AppRole"""
        response = await self._http_handler.post(
            url=f"{self.vault_addr}/v1/auth/approle/login",
            json={
                "role_id": self._role_id,
                "secret_id": self._secret_id
            }
        )
        
        if response.status_code == 200:
            self._token = response.json()["auth"]["client_token"]
            return self._token
        
        raise ValueError("AppRole authentication failed")
    
    async def read_secret(
        self,
        organization_id: str,
        secret_name: str
    ) -> Optional[str]:
        """Read secret from Vault KV v2"""
        token = await self._get_token()
        path = self._get_secret_path(organization_id, secret_name)
        
        headers = {"X-Vault-Token": token}
        if self.namespace:
            headers["X-Vault-Namespace"] = self.namespace
        
        response = await self._http_handler.get(
            url=f"{self.vault_addr}/v1/{path}",
            headers=headers
        )
        
        if response.status_code == 200:
            data = response.json().get("data", {}).get("data", {})
            return data.get("value")
        return None
    
    async def write_secret(
        self,
        organization_id: str,
        secret_name: str,
        secret_value: str,
        metadata: Optional[dict] = None
    ) -> Dict[str, Any]:
        """Write secret to Vault KV v2"""
        token = await self._get_token()
        path = self._get_secret_path(organization_id, secret_name)
        
        headers = {"X-Vault-Token": token}
        if self.namespace:
            headers["X-Vault-Namespace"] = self.namespace
        
        response = await self._http_handler.post(
            url=f"{self.vault_addr}/v1/{path}",
            headers=headers,
            json={
                "data": {
                    "value": secret_value,
                    **(metadata or {})
                }
            }
        )
        
        return response.json()
```

#### Secret Manager Factory

```python
class SecretManagerFactory:
    """Factory for creating tenant-specific secret managers"""
    
    @staticmethod
    def create(
        manager_type: str,
        config: dict
    ) -> TenantSecretManager:
        """Create secret manager based on type"""
        if manager_type == "aws":
            return AWSSecretsManagerTenant(
                region_name=config.get("region_name", "us-east-1"),
                prefix=config.get("prefix", "litellm/enterprise"),
                role_arn=config.get("role_arn")
            )
        elif manager_type == "vault":
            return HashiCorpVaultTenant(
                vault_addr=config["vault_addr"],
                auth_method=config.get("auth_method", "token"),
                mount_point=config.get("mount_point", "secret"),
                namespace=config.get("namespace"),
                token=config.get("token"),
                role_id=config.get("role_id"),
                secret_id=config.get("secret_id")
            )
        else:
            raise ValueError(f"Unknown secret manager type: {manager_type}")
```

### 7. Dashboard Module (`dashboard/`)

#### Dashboard API

```python
from typing import List, Dict, Any, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query

router = APIRouter(prefix="/enterprise/dashboard", tags=["enterprise-dashboard"])

class MetricsService:
    """Service for dashboard metrics"""
    
    def __init__(self, prisma_client: PrismaClient):
        self.prisma_client = prisma_client
    
    async def get_usage_summary(
        self,
        organization_id: str,
        team_id: Optional[str] = None,
        start_date: str = None,
        end_date: str = None
    ) -> Dict[str, Any]:
        """Get usage summary metrics"""
        return {
            "total_requests": await self._count_requests(
                organization_id, team_id, start_date, end_date
            ),
            "total_tokens": await self._sum_tokens(
                organization_id, team_id, start_date, end_date
            ),
            "total_cost": await self._sum_cost(
                organization_id, team_id, start_date, end_date
            ),
            "unique_users": await self._count_unique_users(
                organization_id, team_id, start_date, end_date
            )
        }
    
    async def get_time_series(
        self,
        organization_id: str,
        metric: str,  # requests, tokens, cost
        granularity: str,  # hour, day, week
        start_date: str,
        end_date: str,
        team_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get time series data for charts"""
        pass
    
    async def get_model_breakdown(
        self,
        organization_id: str,
        start_date: str,
        end_date: str,
        team_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get usage breakdown by model"""
        pass
    
    async def get_team_comparison(
        self,
        organization_id: str,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """Get usage comparison across teams"""
        pass
    
    async def get_user_leaderboard(
        self,
        organization_id: str,
        team_id: Optional[str] = None,
        start_date: str = None,
        end_date: str = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """Get top users by usage"""
        pass

@router.get("/summary")
async def get_dashboard_summary(
    organization_id: str,
    team_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth)
):
    """Get dashboard summary metrics"""
    # Validate tenant access
    await validate_tenant_access(user_api_key_dict, organization_id, team_id)
    
    metrics_service = MetricsService(prisma_client)
    return await metrics_service.get_usage_summary(
        organization_id, team_id, start_date, end_date
    )

@router.get("/time-series")
async def get_time_series_data(
    organization_id: str,
    metric: str = Query(..., regex="^(requests|tokens|cost)$"),
    granularity: str = Query("day", regex="^(hour|day|week)$"),
    start_date: str = Query(...),
    end_date: str = Query(...),
    team_id: Optional[str] = None,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth)
):
    """Get time series data for charts"""
    await validate_tenant_access(user_api_key_dict, organization_id, team_id)
    
    metrics_service = MetricsService(prisma_client)
    return await metrics_service.get_time_series(
        organization_id, metric, granularity, start_date, end_date, team_id
    )

@router.get("/models")
async def get_model_breakdown(
    organization_id: str,
    start_date: str,
    end_date: str,
    team_id: Optional[str] = None,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth)
):
    """Get model usage breakdown"""
    await validate_tenant_access(user_api_key_dict, organization_id, team_id)
    
    metrics_service = MetricsService(prisma_client)
    return await metrics_service.get_model_breakdown(
        organization_id, start_date, end_date, team_id
    )

@router.get("/export")
async def export_data(
    organization_id: str,
    format: str = Query("csv", regex="^(csv|json)$"),
    start_date: str = Query(...),
    end_date: str = Query(...),
    team_id: Optional[str] = None,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth)
):
    """Export usage data"""
    await validate_tenant_access(user_api_key_dict, organization_id, team_id)
    
    # Generate export
    data = await generate_export(organization_id, team_id, start_date, end_date)
    
    if format == "csv":
        return StreamingResponse(
            generate_csv(data),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=usage_{start_date}_{end_date}.csv"}
        )
    else:
        return data
```

## Data Models

### Database Schema Extensions

```prisma
// Enterprise-specific schema extensions

// Organization settings for enterprise features
model LiteLLM_EnterpriseOrgSettings {
  id                    String   @id @default(uuid())
  organization_id       String   @unique
  entra_tenant_id       String?
  entra_client_id       String?
  ad_group_mappings     Json     @default("{}")
  default_team_id       String?
  secret_manager_type   String?  // "aws" or "vault"
  secret_manager_config Json     @default("{}")
  rate_limit_config     Json     @default("{}")
  created_at            DateTime @default(now())
  updated_at            DateTime @updatedAt
  
  @@index([organization_id])
}

// AD Group to Role/Team mappings
model LiteLLM_ADGroupMapping {
  id              String   @id @default(uuid())
  organization_id String
  ad_group_id     String
  role            String?  // org_admin, team_admin, team_member
  team_id         String?
  priority        Int      @default(0)
  created_at      DateTime @default(now())
  updated_at      DateTime @updatedAt
  
  @@unique([organization_id, ad_group_id])
  @@index([organization_id])
}

// Rate limit configurations
model LiteLLM_RateLimitConfig {
  id            String   @id @default(uuid())
  entity_type   String   // organization, team, user, key
  entity_id     String
  rpm_limit     Int?
  tpm_limit     Int?
  window_seconds Int     @default(60)
  created_at    DateTime @default(now())
  updated_at    DateTime @updatedAt
  
  @@unique([entity_type, entity_id])
  @@index([entity_type, entity_id])
}

// Secret metadata (actual secrets stored externally)
model LiteLLM_SecretMetadata {
  id              String   @id @default(uuid())
  organization_id String
  secret_name     String
  secret_type     String   // api_key, credential, config
  provider        String?  // openai, anthropic, azure, etc.
  description     String?
  expires_at      DateTime?
  last_rotated_at DateTime?
  created_at      DateTime @default(now())
  created_by      String
  updated_at      DateTime @updatedAt
  
  @@unique([organization_id, secret_name])
  @@index([organization_id])
}

// Extended audit log with enterprise fields
model LiteLLM_EnterpriseAuditLog {
  id              String   @id @default(uuid())
  timestamp       DateTime @default(now())
  action          String
  actor_id        String
  actor_type      String
  resource_type   String
  resource_id     String
  organization_id String?
  team_id         String?
  ip_address      String?
  user_agent      String?
  before_value    Json?
  after_value     Json?
  metadata        Json     @default("{}")
  
  @@index([organization_id])
  @@index([actor_id])
  @@index([timestamp])
  @@index([action])
}
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Organization CRUD Round-Trip

*For any* valid organization creation request with alias, budget config, and metadata, creating the organization and then retrieving it by ID SHALL return an organization with matching alias, budget_id referencing a valid budget, and equivalent metadata.

**Validates: Requirements 1.1, 1.2**

### Property 2: Team Organization Constraint

*For any* team in the system, the team SHALL have exactly one non-null organization_id that references an existing organization.

**Validates: Requirements 2.2**

### Property 3: Cascade Delete Completeness

*For any* organization that is deleted, there SHALL be no teams, organization memberships, or API keys in the database that reference the deleted organization_id.

**Validates: Requirements 1.5**

### Property 4: Tenant Context Extraction

*For any* authenticated request with a valid user API key, the tenant middleware SHALL extract a tenant context containing the correct organization_id, team_id (if applicable), user_id, and role matching the authenticated user's memberships.

**Validates: Requirements 4.1, 4.2**

### Property 5: Tenant Isolation Enforcement

*For any* API request from a user in organization A attempting to access a resource belonging to organization B (where A ≠ B), the request SHALL be rejected with a 403 status code and an audit log entry SHALL be created.

**Validates: Requirements 4.3, 4.4, 4.5, 4.6**

### Property 6: JWT Token Validation

*For any* JWT token, if the token is valid (correct signature, not expired, correct audience and issuer), the Entra SSO handler SHALL return the extracted claims; if the token is invalid or expired, the handler SHALL return a 401 error.

**Validates: Requirements 5.2, 5.3, 5.5**

### Property 7: Token Cache Consistency

*For any* valid JWT token that is validated twice within the cache TTL, the second validation SHALL use the cached result and return identical claims to the first validation.

**Validates: Requirements 5.7**

### Property 8: AD Group to Role Mapping

*For any* user authenticating with AD groups and an organization with configured group-to-role mappings, the user SHALL be assigned the highest-priority role that matches any of their AD groups, or the default role if no groups match.

**Validates: Requirements 6.1, 6.2, 6.4, 6.5**

### Property 9: AD Group to Team Mapping

*For any* user authenticating with AD groups and an organization with configured group-to-team mappings, the user's team memberships SHALL be updated to include all teams mapped from their AD groups.

**Validates: Requirements 6.3, 6.7**

### Property 10: Wildcard Group Matching

*For any* AD group mapping rule with a wildcard pattern, the rule SHALL match all AD group IDs that satisfy the pattern according to glob-style matching.

**Validates: Requirements 6.6**

### Property 11: Cost Attribution Completeness

*For any* completed API request with organization_id, team_id, user_id, and api_key, the cost tracker SHALL create or update daily spend records for each entity level with the correct cost, token counts, and model attribution.

**Validates: Requirements 8.1, 8.3, 8.5, 8.6**

### Property 12: Cost Aggregation Accuracy

*For any* time period and entity, the sum of daily spend records within that period SHALL equal the total returned by the cost aggregation query for that entity and period.

**Validates: Requirements 8.2**

### Property 13: Budget Soft Limit Behavior

*For any* entity with a configured soft budget limit, when the entity's current spend reaches or exceeds the soft limit, the budget manager SHALL trigger an alert but SHALL allow the request to proceed.

**Validates: Requirements 9.2, 9.5**

### Property 14: Budget Hard Limit Enforcement

*For any* entity with a configured hard budget limit, when the entity's current spend reaches or exceeds the hard limit, the budget manager SHALL reject the request with a 429 status code.

**Validates: Requirements 9.3, 9.6**

### Property 15: Budget Period Reset

*For any* entity with a budget period configuration, when the current time crosses a period boundary, the budget manager SHALL reset the current spend to zero for budget enforcement purposes while preserving historical data.

**Validates: Requirements 9.4**

### Property 16: Rate Limit RPM Enforcement

*For any* entity with a configured RPM limit, if the number of requests in the current sliding window exceeds the limit, subsequent requests SHALL be rejected with a 429 status code and a Retry-After header.

**Validates: Requirements 11.1, 11.4**

### Property 17: Rate Limit TPM Enforcement

*For any* entity with a configured TPM limit, if the sum of tokens in the current sliding window exceeds the limit, subsequent requests SHALL be rejected with a 429 status code.

**Validates: Requirements 11.2**

### Property 18: Rate Limit Headers

*For any* API response, the response SHALL include X-RateLimit-Limit, X-RateLimit-Remaining, and X-RateLimit-Reset headers reflecting the current rate limit state for the requesting entity.

**Validates: Requirements 11.5**

### Property 19: Audit Log Completeness

*For any* administrative action (create, update, delete) on organizations, teams, users, or API keys, an audit log entry SHALL be created containing the actor_id, timestamp, action type, resource_type, resource_id, and before/after values (for updates).

**Validates: Requirements 12.1, 12.4, 12.5**

### Property 20: Authentication Event Logging

*For any* authentication attempt (successful or failed), an audit log entry SHALL be created with the user identifier, timestamp, success status, and IP address.

**Validates: Requirements 12.2**

### Property 21: Security Violation Logging

*For any* authorization failure or tenant isolation violation, an audit log entry SHALL be created with action type "access_denied" and metadata describing the violation.

**Validates: Requirements 12.3**

### Property 22: Secret Round-Trip with Tenant Isolation

*For any* secret written to a secret manager for organization A, reading the secret with organization A's context SHALL return the original value, and reading with organization B's context (where A ≠ B) SHALL return null or an error.

**Validates: Requirements 13.1, 13.2, 14.1, 14.2, 15.1, 15.2**

### Property 23: Secret Access Audit Trail

*For any* secret read, write, or delete operation, an audit log entry SHALL be created with the actor, secret name (not value), organization_id, and operation type.

**Validates: Requirements 13.5, 14.5, 15.6**

### Property 24: Dashboard Metrics Tenant Filtering

*For any* dashboard metrics query for organization A, the returned data SHALL only include metrics from requests attributed to organization A, with no data leakage from other organizations.

**Validates: Requirements 16.7**

### Property 25: Metrics Aggregation Consistency

*For any* time-series metrics query, the sum of values across all time buckets SHALL equal the total returned by a summary query for the same entity and time range.

**Validates: Requirements 16.1, 16.2**

### Property 26: Error Handling Graceful Degradation

*For any* external service failure (Redis, secret manager), the system SHALL either use cached data, apply fallback behavior, or return a meaningful error without crashing, and SHALL log the failure.

**Validates: Requirements 22.1, 22.4, 22.5**

## Error Handling

### Error Categories

| Category | HTTP Status | Error Code | Description |
|----------|-------------|------------|-------------|
| Authentication | 401 | `auth_error` | Invalid or expired token |
| Authorization | 403 | `forbidden` | Insufficient permissions |
| Tenant Isolation | 403 | `tenant_violation` | Cross-tenant access attempt |
| Rate Limit | 429 | `rate_limit_exceeded` | RPM or TPM limit exceeded |
| Budget Exceeded | 429 | `budget_exceeded` | Hard budget limit reached |
| Not Found | 404 | `not_found` | Resource does not exist |
| Validation | 400 | `validation_error` | Invalid request parameters |
| External Service | 503 | `service_unavailable` | External dependency failure |
| Internal | 500 | `internal_error` | Unexpected server error |

### Error Response Format

```python
class EnterpriseErrorResponse(BaseModel):
    """Standard error response format"""
    error: str  # Error code
    message: str  # Human-readable message
    details: Optional[Dict[str, Any]] = None  # Additional context
    request_id: Optional[str] = None  # For tracing
    retry_after: Optional[int] = None  # For rate limits

# Example error responses
TENANT_VIOLATION_ERROR = EnterpriseErrorResponse(
    error="tenant_violation",
    message="Access denied: Resource belongs to a different organization",
    details={"resource_type": "team", "resource_id": "team-123"}
)

RATE_LIMIT_ERROR = EnterpriseErrorResponse(
    error="rate_limit_exceeded",
    message="Rate limit exceeded. Please retry after the specified time.",
    details={"limit": 100, "remaining": 0, "reset_at": 1699999999},
    retry_after=60
)

BUDGET_EXCEEDED_ERROR = EnterpriseErrorResponse(
    error="budget_exceeded",
    message="Budget limit exceeded for this organization",
    details={"current_spend": 1000.0, "budget_limit": 1000.0, "reset_at": "2024-02-01"}
)
```

### Circuit Breaker Pattern

```python
from enum import Enum
from datetime import datetime, timedelta
from typing import Callable, TypeVar, Generic

T = TypeVar('T')

class CircuitState(Enum):
    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery

class CircuitBreaker(Generic[T]):
    """Circuit breaker for external service calls"""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 30,
        half_open_max_calls: int = 3
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.half_open_calls = 0
    
    async def call(
        self,
        func: Callable[..., T],
        fallback: Optional[Callable[..., T]] = None,
        *args,
        **kwargs
    ) -> T:
        """Execute function with circuit breaker protection"""
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                self.half_open_calls = 0
            elif fallback:
                return await fallback(*args, **kwargs)
            else:
                raise ServiceUnavailableError("Circuit breaker is open")
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure()
            if fallback:
                return await fallback(*args, **kwargs)
            raise
    
    def _should_attempt_reset(self) -> bool:
        if self.last_failure_time is None:
            return True
        return datetime.utcnow() - self.last_failure_time > timedelta(
            seconds=self.recovery_timeout
        )
    
    def _on_success(self):
        if self.state == CircuitState.HALF_OPEN:
            self.half_open_calls += 1
            if self.half_open_calls >= self.half_open_max_calls:
                self.state = CircuitState.CLOSED
                self.failure_count = 0
    
    def _on_failure(self):
        self.failure_count += 1
        self.last_failure_time = datetime.utcnow()
        
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
        elif self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
```

### Retry Policy

```python
from typing import Type, Tuple
import asyncio
import random

class RetryPolicy:
    """Configurable retry policy with exponential backoff"""
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        exponential_base: float = 2.0,
        jitter: bool = True,
        retryable_exceptions: Tuple[Type[Exception], ...] = (Exception,)
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
        self.retryable_exceptions = retryable_exceptions
    
    async def execute(self, func, *args, **kwargs):
        """Execute function with retry logic"""
        last_exception = None
        
        for attempt in range(self.max_retries + 1):
            try:
                return await func(*args, **kwargs)
            except self.retryable_exceptions as e:
                last_exception = e
                if attempt < self.max_retries:
                    delay = self._calculate_delay(attempt)
                    await asyncio.sleep(delay)
        
        raise last_exception
    
    def _calculate_delay(self, attempt: int) -> float:
        delay = min(
            self.base_delay * (self.exponential_base ** attempt),
            self.max_delay
        )
        if self.jitter:
            delay = delay * (0.5 + random.random())
        return delay
```

## Testing Strategy

### Dual Testing Approach

The enterprise module requires both unit tests and property-based tests for comprehensive coverage:

- **Unit tests**: Verify specific examples, edge cases, and error conditions
- **Property tests**: Verify universal properties across all inputs using randomized testing

### Property-Based Testing Configuration

- **Library**: `hypothesis` for Python property-based testing
- **Minimum iterations**: 100 per property test
- **Tag format**: `Feature: litellm-custom-enterprise, Property {number}: {property_text}`

### Test Categories

#### 1. Multi-Tenant Tests

```python
# Unit tests
- test_create_organization_success
- test_create_organization_duplicate_alias
- test_delete_organization_cascades
- test_team_belongs_to_one_org

# Property tests
- test_property_org_crud_roundtrip
- test_property_team_org_constraint
- test_property_cascade_delete_completeness
```

#### 2. Authentication Tests

```python
# Unit tests
- test_validate_valid_jwt
- test_validate_expired_jwt
- test_validate_invalid_signature
- test_extract_claims_from_token

# Property tests
- test_property_jwt_validation
- test_property_token_cache_consistency
```

#### 3. Tenant Isolation Tests

```python
# Unit tests
- test_extract_tenant_context
- test_reject_missing_tenant_context
- test_prevent_cross_tenant_access

# Property tests
- test_property_tenant_context_extraction
- test_property_tenant_isolation_enforcement
```

#### 4. Cost Tracking Tests

```python
# Unit tests
- test_calculate_cost_from_tokens
- test_record_cost_to_daily_spend
- test_aggregate_costs_by_period

# Property tests
- test_property_cost_attribution_completeness
- test_property_cost_aggregation_accuracy
```

#### 5. Budget Management Tests

```python
# Unit tests
- test_check_budget_under_limit
- test_check_budget_soft_limit_reached
- test_check_budget_hard_limit_exceeded
- test_budget_period_reset

# Property tests
- test_property_budget_soft_limit_behavior
- test_property_budget_hard_limit_enforcement
- test_property_budget_period_reset
```

#### 6. Rate Limiting Tests

```python
# Unit tests
- test_rate_limit_under_limit
- test_rate_limit_exceeded
- test_rate_limit_headers_present
- test_sliding_window_calculation

# Property tests
- test_property_rate_limit_rpm_enforcement
- test_property_rate_limit_tpm_enforcement
- test_property_rate_limit_headers
```

#### 7. Audit Logging Tests

```python
# Unit tests
- test_log_create_action
- test_log_update_with_before_after
- test_log_authentication_event
- test_sanitize_sensitive_fields

# Property tests
- test_property_audit_log_completeness
- test_property_authentication_event_logging
- test_property_security_violation_logging
```

#### 8. Secret Management Tests

```python
# Unit tests
- test_aws_read_secret
- test_aws_write_secret
- test_vault_read_secret
- test_vault_write_secret
- test_tenant_isolation_secrets

# Property tests
- test_property_secret_roundtrip_with_isolation
- test_property_secret_access_audit_trail
```

### Integration Tests

```python
# End-to-end flows
- test_e2e_sso_login_flow
- test_e2e_create_org_team_user_key
- test_e2e_request_with_cost_tracking
- test_e2e_budget_enforcement_flow
- test_e2e_rate_limit_enforcement_flow
```

### Load Tests

```python
# Performance tests
- test_load_concurrent_requests_rate_limiting
- test_load_cost_tracking_throughput
- test_load_audit_logging_throughput
```
