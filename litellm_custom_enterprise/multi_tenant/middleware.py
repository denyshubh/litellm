"""
Tenant Middleware

Provides request-level tenant isolation and context injection for
multi-tenant enterprise deployments.

The middleware:
1. Extracts tenant context from authenticated requests (Requirement 4.1)
2. Injects tenant filters into database queries (Requirement 4.2)
3. Validates cross-tenant access (Requirement 4.3, 4.4, 4.5)
4. Logs security violations (Requirement 4.6)

Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6
"""

import logging
import re
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)


class TenantAccessDeniedError(Exception):
    """Raised when a tenant access violation is detected."""
    
    def __init__(
        self,
        message: str,
        organization_id: Optional[str] = None,
        team_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None
    ):
        self.message = message
        self.organization_id = organization_id
        self.team_id = team_id
        self.resource_type = resource_type
        self.resource_id = resource_id
        super().__init__(message)


class TenantContextMissingError(Exception):
    """Raised when tenant context is required but missing."""
    
    def __init__(self, message: str = "Tenant context is required"):
        self.message = message
        super().__init__(message)


# Routes that don't require tenant context
EXEMPT_ROUTES: Set[str] = {
    "/health",
    "/health/liveliness",
    "/health/readiness",
    "/",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/metrics",
    "/v1/models",
    "/models",
}

# Route prefixes that don't require tenant context
EXEMPT_ROUTE_PREFIXES: List[str] = [
    "/auth/",
    "/sso/",
    "/key/generate",
    "/key/info",
    # Standard LiteLLM management endpoints - let them handle their own auth
    "/organization/",
    "/team/",
    "/user/",
    "/model/",
    "/budget/",
    "/global/",
    "/config/",
    "/spend/",
]

# Routes that require tenant validation with resource extraction patterns
# Format: (method, pattern, resource_type, id_param_name)
TENANT_VALIDATED_ROUTES: List[Tuple[str, str, str, str]] = [
    # Organization routes
    ("GET", r"/organization/(?P<organization_id>[^/]+)", "organization", "organization_id"),
    ("PUT", r"/organization/(?P<organization_id>[^/]+)", "organization", "organization_id"),
    ("DELETE", r"/organization/(?P<organization_id>[^/]+)", "organization", "organization_id"),
    # Team routes
    ("GET", r"/team/(?P<team_id>[^/]+)", "team", "team_id"),
    ("PUT", r"/team/(?P<team_id>[^/]+)", "team", "team_id"),
    ("DELETE", r"/team/(?P<team_id>[^/]+)", "team", "team_id"),
    # Key routes
    ("GET", r"/key/(?P<key_id>[^/]+)", "key", "key_id"),
    ("DELETE", r"/key/(?P<key_id>[^/]+)", "key", "key_id"),
    # User routes
    ("GET", r"/user/(?P<user_id>[^/]+)", "user", "user_id"),
    ("PUT", r"/user/(?P<user_id>[^/]+)", "user", "user_id"),
    # Enterprise routes
    ("GET", r"/enterprise/organization/(?P<organization_id>[^/]+)", "organization", "organization_id"),
    ("PUT", r"/enterprise/organization/(?P<organization_id>[^/]+)", "organization", "organization_id"),
    ("DELETE", r"/enterprise/organization/(?P<organization_id>[^/]+)", "organization", "organization_id"),
    ("GET", r"/enterprise/team/(?P<team_id>[^/]+)", "team", "team_id"),
    ("PUT", r"/enterprise/team/(?P<team_id>[^/]+)", "team", "team_id"),
    ("DELETE", r"/enterprise/team/(?P<team_id>[^/]+)", "team", "team_id"),
]


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Middleware for tenant isolation and context injection.
    
    This middleware intercepts all requests and:
    1. Extracts tenant context from the authenticated user (UserAPIKeyAuth)
    2. Injects the tenant context into the request state
    3. Validates that the user has access to the requested resources
    4. Logs security violations when cross-tenant access is attempted
    
    Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        audit_logger: Optional audit logger for security violation logging
        enforce_isolation: Whether to enforce tenant isolation (default True)
        exempt_routes: Additional routes to exempt from tenant validation
    """
    
    def __init__(
        self,
        app: Any,
        prisma_client: Optional[Any] = None,
        audit_logger: Optional[Any] = None,
        enforce_isolation: bool = True,
        exempt_routes: Optional[Set[str]] = None
    ):
        """
        Initialize the TenantMiddleware.
        
        Args:
            app: The FastAPI/Starlette application.
            prisma_client: The Prisma client for database operations.
            audit_logger: Optional audit logger for security events.
            enforce_isolation: Whether to enforce tenant isolation.
            exempt_routes: Additional routes to exempt from validation.
        """
        super().__init__(app)
        self.prisma_client = prisma_client
        self.audit_logger = audit_logger
        self.enforce_isolation = enforce_isolation
        self.exempt_routes = EXEMPT_ROUTES.copy()
        if exempt_routes:
            self.exempt_routes.update(exempt_routes)
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Response]
    ) -> Response:
        """
        Process the request and inject tenant context.
        
        Requirements: 4.1, 4.2, 4.3
        
        Args:
            request: The incoming HTTP request.
            call_next: The next middleware/handler in the chain.
        
        Returns:
            The HTTP response.
        """
        # Check if route is exempt from tenant validation
        if self._is_exempt_route(request):
            return await call_next(request)
        
        # Extract user authentication from request state
        # This is set by LiteLLM's authentication middleware
        user_auth = getattr(request.state, "user_api_key_dict", None)
        
        if user_auth is None:
            # No authentication - let the request proceed
            # LiteLLM's auth middleware will handle unauthorized requests
            return await call_next(request)
        
        try:
            # Build tenant context from user authentication (Requirement 4.1)
            tenant_context = await self._build_tenant_context(user_auth, request)
            
            if tenant_context is None:
                # User doesn't have tenant context (e.g., proxy admin)
                # Allow request to proceed without tenant filtering
                return await call_next(request)
            
            # Inject tenant context into request state (Requirement 4.2)
            request.state.tenant_context = tenant_context
            
            # Validate tenant access for the requested resource (Requirement 4.3, 4.4, 4.5)
            if self.enforce_isolation:
                await self._validate_tenant_access(request, tenant_context)
            
            # Process the request
            response = await call_next(request)
            return response
            
        except TenantAccessDeniedError as e:
            # Log security violation (Requirement 4.6)
            await self._log_security_violation(request, user_auth, e)
            
            return JSONResponse(
                status_code=403,
                content={
                    "error": "access_denied",
                    "message": "You do not have access to this resource",
                    "detail": e.message
                }
            )
        except TenantContextMissingError as e:
            return JSONResponse(
                status_code=403,
                content={
                    "error": "tenant_context_required",
                    "message": e.message
                }
            )
        except Exception as e:
            logger.exception(f"Error in tenant middleware: {e}")
            # Don't expose internal errors - return generic error
            return JSONResponse(
                status_code=500,
                content={
                    "error": "internal_error",
                    "message": "An internal error occurred"
                }
            )
    
    def _is_exempt_route(self, request: Request) -> bool:
        """
        Check if the route is exempt from tenant validation.
        
        Args:
            request: The incoming HTTP request.
        
        Returns:
            True if the route is exempt, False otherwise.
        """
        path = request.url.path
        
        # Check exact matches
        if path in self.exempt_routes:
            return True
        
        # Check prefix matches
        for prefix in EXEMPT_ROUTE_PREFIXES:
            if path.startswith(prefix):
                return True
        
        return False
    
    async def _build_tenant_context(
        self,
        user_auth: Any,
        request: Request
    ) -> Optional[TenantContext]:
        """
        Build tenant context from user authentication.
        
        Extracts organization_id, team_id, user_id, and role from the
        UserAPIKeyAuth object populated by LiteLLM's authentication.
        
        Requirements: 4.1, 4.2
        
        Args:
            user_auth: The UserAPIKeyAuth object from authentication.
            request: The incoming HTTP request.
        
        Returns:
            TenantContext if user has tenant association, None otherwise.
        """
        # Extract organization ID
        # LiteLLM uses org_id in UserAPIKeyAuth
        organization_id = getattr(user_auth, "org_id", None)
        
        # If no organization, check if it's in the request body/params
        if organization_id is None:
            organization_id = await self._extract_org_from_request(request)
        
        if organization_id is None:
            # User is not associated with an organization
            # This could be a proxy admin or system user
            return None
        
        # Extract team ID
        team_id = getattr(user_auth, "team_id", None)
        
        # Extract user ID
        user_id = getattr(user_auth, "user_id", None)
        if user_id is None:
            # Try to get from key metadata
            user_id = getattr(user_auth, "key_alias", "unknown")
        
        # Determine role
        role = await self._determine_user_role(user_auth, organization_id, team_id)
        
        # Extract AD groups if present (for SSO integration)
        ad_groups = getattr(user_auth, "ad_groups", []) or []
        
        return TenantContext(
            organization_id=organization_id,
            team_id=team_id,
            user_id=user_id,
            role=role,
            ad_groups=ad_groups
        )
    
    async def _extract_org_from_request(self, request: Request) -> Optional[str]:
        """
        Extract organization ID from request parameters or body.
        
        Args:
            request: The incoming HTTP request.
        
        Returns:
            Organization ID if found, None otherwise.
        """
        # Check query parameters
        org_id = request.query_params.get("organization_id")
        if org_id:
            return org_id
        
        # Check path parameters (for routes like /organization/{org_id})
        path_params = request.path_params
        if "organization_id" in path_params:
            return path_params["organization_id"]
        
        return None
    
    async def _determine_user_role(
        self,
        user_auth: Any,
        organization_id: str,
        team_id: Optional[str]
    ) -> TenantRole:
        """
        Determine the user's role within the tenant context.
        
        Requirements: 4.1
        
        Args:
            user_auth: The UserAPIKeyAuth object.
            organization_id: The organization ID.
            team_id: The team ID (optional).
        
        Returns:
            The user's TenantRole.
        """
        # Check if user has explicit role in auth
        user_role = getattr(user_auth, "user_role", None)
        
        if user_role:
            # Map LiteLLM roles to TenantRole
            role_str = str(user_role).lower()
            if "admin" in role_str and "org" in role_str:
                return TenantRole.ORG_ADMIN
            elif "admin" in role_str:
                return TenantRole.TEAM_ADMIN
        
        # If we have a prisma client, look up the role from membership
        if self.prisma_client and organization_id:
            user_id = getattr(user_auth, "user_id", None)
            if user_id:
                try:
                    membership = await self.prisma_client.db.litellm_organizationmembership.find_first(
                        where={
                            "user_id": user_id,
                            "organization_id": organization_id
                        }
                    )
                    if membership and membership.user_role:
                        try:
                            return TenantRole(membership.user_role)
                        except ValueError:
                            pass
                except Exception as e:
                    logger.warning(f"Failed to lookup user role: {e}")
        
        # Default to team member
        return TenantRole.TEAM_MEMBER
    
    async def _validate_tenant_access(
        self,
        request: Request,
        context: TenantContext
    ) -> None:
        """
        Validate that the user has access to the requested resource.
        
        Requirements: 4.3, 4.4, 4.5
        
        Args:
            request: The incoming HTTP request.
            context: The tenant context.
        
        Raises:
            TenantAccessDeniedError: If access is denied.
        """
        method = request.method
        path = request.url.path
        
        # Check if this route requires tenant validation
        for route_method, pattern, resource_type, id_param in TENANT_VALIDATED_ROUTES:
            if method != route_method:
                continue
            
            match = re.match(pattern, path)
            if match:
                resource_id = match.group(id_param)
                await self._validate_resource_access(
                    context, resource_type, resource_id, request
                )
                return
        
        # For other routes, validate based on request body/params
        await self._validate_request_params(request, context)
    
    async def _validate_resource_access(
        self,
        context: TenantContext,
        resource_type: str,
        resource_id: str,
        request: Request
    ) -> None:
        """
        Validate access to a specific resource.
        
        Requirements: 4.4, 4.5
        
        Args:
            context: The tenant context.
            resource_type: Type of resource (organization, team, key, user).
            resource_id: The resource identifier.
            request: The incoming HTTP request.
        
        Raises:
            TenantAccessDeniedError: If access is denied.
        """
        if resource_type == "organization":
            # User can only access their own organization
            if resource_id != context.organization_id:
                raise TenantAccessDeniedError(
                    message=f"Access denied to organization {resource_id}",
                    organization_id=context.organization_id,
                    resource_type="organization",
                    resource_id=resource_id
                )
        
        elif resource_type == "team":
            # Validate team belongs to user's organization
            if self.prisma_client:
                team = await self.prisma_client.db.litellm_teamtable.find_unique(
                    where={"team_id": resource_id}
                )
                if team is None:
                    raise TenantAccessDeniedError(
                        message=f"Team {resource_id} not found",
                        organization_id=context.organization_id,
                        resource_type="team",
                        resource_id=resource_id
                    )
                if team.organization_id != context.organization_id:
                    raise TenantAccessDeniedError(
                        message=f"Access denied to team {resource_id}",
                        organization_id=context.organization_id,
                        team_id=context.team_id,
                        resource_type="team",
                        resource_id=resource_id
                    )
                
                # If user is team member (not org admin), check team membership
                if context.role == TenantRole.TEAM_MEMBER:
                    if context.team_id and context.team_id != resource_id:
                        raise TenantAccessDeniedError(
                            message=f"Access denied to team {resource_id}",
                            organization_id=context.organization_id,
                            team_id=context.team_id,
                            resource_type="team",
                            resource_id=resource_id
                        )
        
        elif resource_type == "key":
            # Validate key belongs to user's organization/team
            if self.prisma_client:
                key = await self.prisma_client.db.litellm_verificationtoken.find_first(
                    where={"token": resource_id}
                )
                if key is None:
                    # Try by key_name/alias
                    key = await self.prisma_client.db.litellm_verificationtoken.find_first(
                        where={"key_alias": resource_id}
                    )
                
                if key:
                    # Check organization match
                    key_org_id = getattr(key, "org_id", None) or getattr(key, "organization_id", None)
                    if key_org_id and key_org_id != context.organization_id:
                        raise TenantAccessDeniedError(
                            message=f"Access denied to key",
                            organization_id=context.organization_id,
                            resource_type="key",
                            resource_id=resource_id
                        )
                    
                    # Check team match for non-admins
                    if context.role == TenantRole.TEAM_MEMBER:
                        key_team_id = getattr(key, "team_id", None)
                        if key_team_id and context.team_id and key_team_id != context.team_id:
                            raise TenantAccessDeniedError(
                                message=f"Access denied to key",
                                organization_id=context.organization_id,
                                team_id=context.team_id,
                                resource_type="key",
                                resource_id=resource_id
                            )
        
        elif resource_type == "user":
            # Users can access their own info, admins can access org users
            if resource_id != context.user_id:
                if context.role not in [TenantRole.ORG_ADMIN, TenantRole.TEAM_ADMIN]:
                    raise TenantAccessDeniedError(
                        message=f"Access denied to user {resource_id}",
                        organization_id=context.organization_id,
                        resource_type="user",
                        resource_id=resource_id
                    )
                
                # Admins can only access users in their org
                if self.prisma_client:
                    membership = await self.prisma_client.db.litellm_organizationmembership.find_first(
                        where={
                            "user_id": resource_id,
                            "organization_id": context.organization_id
                        }
                    )
                    if membership is None:
                        raise TenantAccessDeniedError(
                            message=f"User {resource_id} not in organization",
                            organization_id=context.organization_id,
                            resource_type="user",
                            resource_id=resource_id
                        )
    
    async def _validate_request_params(
        self,
        request: Request,
        context: TenantContext
    ) -> None:
        """
        Validate tenant context in request parameters and body.
        
        Requirements: 4.3
        
        Args:
            request: The incoming HTTP request.
            context: The tenant context.
        
        Raises:
            TenantAccessDeniedError: If access is denied.
        """
        # Check query parameters
        query_org_id = request.query_params.get("organization_id")
        if query_org_id and query_org_id != context.organization_id:
            raise TenantAccessDeniedError(
                message="Cannot access resources from another organization",
                organization_id=context.organization_id,
                resource_type="query_param",
                resource_id=query_org_id
            )
        
        query_team_id = request.query_params.get("team_id")
        if query_team_id and context.team_id:
            # Validate team belongs to org
            if self.prisma_client:
                team = await self.prisma_client.db.litellm_teamtable.find_unique(
                    where={"team_id": query_team_id}
                )
                if team and team.organization_id != context.organization_id:
                    raise TenantAccessDeniedError(
                        message="Cannot access resources from another organization's team",
                        organization_id=context.organization_id,
                        team_id=context.team_id,
                        resource_type="query_param",
                        resource_id=query_team_id
                    )
    
    async def _log_security_violation(
        self,
        request: Request,
        user_auth: Any,
        error: TenantAccessDeniedError
    ) -> None:
        """
        Log a security violation to the audit log.
        
        Requirements: 4.6
        
        Args:
            request: The incoming HTTP request.
            user_auth: The user authentication object.
            error: The access denied error.
        """
        logger.warning(
            f"Tenant access violation: {error.message} | "
            f"User: {getattr(user_auth, 'user_id', 'unknown')} | "
            f"Path: {request.url.path} | "
            f"Method: {request.method} | "
            f"Resource: {error.resource_type}:{error.resource_id}"
        )
        
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="access_denied",
                    actor_id=getattr(user_auth, "user_id", "unknown"),
                    actor_type="user",
                    resource_type=error.resource_type or "unknown",
                    resource_id=error.resource_id or "unknown",
                    organization_id=error.organization_id,
                    team_id=error.team_id,
                    request=request,
                    metadata={
                        "error_message": error.message,
                        "path": str(request.url.path),
                        "method": request.method,
                        "attempted_org_id": error.organization_id,
                        "attempted_team_id": error.team_id
                    }
                )
            except Exception as e:
                logger.error(f"Failed to log security violation to audit log: {e}")



class TenantFilter:
    """
    Helper class for injecting tenant filters into database queries.
    
    This class provides methods to build tenant-scoped query filters
    that ensure data isolation between tenants.
    
    Requirements: 4.2
    
    Example:
        >>> filter = TenantFilter(tenant_context)
        >>> where_clause = filter.for_organization()
        >>> orgs = await prisma.litellm_organizationtable.find_many(where=where_clause)
    """
    
    def __init__(self, context: TenantContext):
        """
        Initialize the TenantFilter.
        
        Args:
            context: The tenant context to filter by.
        """
        self.context = context
    
    def for_organization(self) -> Dict[str, Any]:
        """
        Build filter for organization-scoped queries.
        
        Returns:
            Where clause dict for organization queries.
        """
        return {"organization_id": self.context.organization_id}
    
    def for_team(self, include_org: bool = True) -> Dict[str, Any]:
        """
        Build filter for team-scoped queries.
        
        Args:
            include_org: Whether to include organization filter.
        
        Returns:
            Where clause dict for team queries.
        """
        filters: Dict[str, Any] = {}
        
        if include_org:
            filters["organization_id"] = self.context.organization_id
        
        # If user is team member (not admin), restrict to their team
        if self.context.role == TenantRole.TEAM_MEMBER and self.context.team_id:
            filters["team_id"] = self.context.team_id
        
        return filters
    
    def for_key(self) -> Dict[str, Any]:
        """
        Build filter for API key queries.
        
        Returns:
            Where clause dict for key queries.
        """
        filters: Dict[str, Any] = {}
        
        # Filter by organization
        if self.context.organization_id:
            filters["org_id"] = self.context.organization_id
        
        # If user is team member, restrict to their team's keys
        if self.context.role == TenantRole.TEAM_MEMBER and self.context.team_id:
            filters["team_id"] = self.context.team_id
        
        return filters
    
    def for_user(self) -> Dict[str, Any]:
        """
        Build filter for user queries within organization.
        
        Returns:
            Where clause dict for user queries.
        """
        # Users are filtered through organization membership
        return {"organization_id": self.context.organization_id}
    
    def for_spend(self, entity_type: str) -> Dict[str, Any]:
        """
        Build filter for spend tracking queries.
        
        Args:
            entity_type: Type of spend entity (organization, team, user).
        
        Returns:
            Where clause dict for spend queries.
        """
        if entity_type == "organization":
            return {"organization_id": self.context.organization_id}
        elif entity_type == "team":
            filters = {"organization_id": self.context.organization_id}
            if self.context.team_id:
                filters["team_id"] = self.context.team_id
            return filters
        elif entity_type == "user":
            return {"user_id": self.context.user_id}
        else:
            return {}
    
    def can_access_team(self, team_id: str) -> bool:
        """
        Check if the user can access a specific team.
        
        Args:
            team_id: The team ID to check.
        
        Returns:
            True if access is allowed, False otherwise.
        """
        # Org admins can access all teams in their org
        if self.context.role == TenantRole.ORG_ADMIN:
            return True
        
        # Team admins can access their team
        if self.context.role == TenantRole.TEAM_ADMIN:
            return self.context.team_id == team_id
        
        # Team members can only access their own team
        return self.context.team_id == team_id
    
    def can_manage_team(self, team_id: str) -> bool:
        """
        Check if the user can manage (create/update/delete) a team.
        
        Args:
            team_id: The team ID to check.
        
        Returns:
            True if management is allowed, False otherwise.
        """
        # Only org admins can manage teams
        if self.context.role == TenantRole.ORG_ADMIN:
            return True
        
        # Team admins can manage their own team
        if self.context.role == TenantRole.TEAM_ADMIN:
            return self.context.team_id == team_id
        
        return False


def get_tenant_context(request: Request) -> Optional[TenantContext]:
    """
    Get the tenant context from a request.
    
    This is a convenience function for extracting the tenant context
    that was injected by the TenantMiddleware.
    
    Args:
        request: The FastAPI request object.
    
    Returns:
        The TenantContext if present, None otherwise.
    """
    return getattr(request.state, "tenant_context", None)


def require_tenant_context(request: Request) -> TenantContext:
    """
    Get the tenant context from a request, raising if not present.
    
    Args:
        request: The FastAPI request object.
    
    Returns:
        The TenantContext.
    
    Raises:
        TenantContextMissingError: If tenant context is not present.
    """
    context = get_tenant_context(request)
    if context is None:
        raise TenantContextMissingError(
            "This endpoint requires tenant context. "
            "Ensure you are authenticated with an organization-scoped API key."
        )
    return context


def get_tenant_filter(request: Request) -> Optional[TenantFilter]:
    """
    Get a TenantFilter for the current request.
    
    Args:
        request: The FastAPI request object.
    
    Returns:
        TenantFilter if tenant context is present, None otherwise.
    """
    context = get_tenant_context(request)
    if context is None:
        return None
    return TenantFilter(context)


def require_org_admin(request: Request) -> TenantContext:
    """
    Require that the user is an organization admin.
    
    Args:
        request: The FastAPI request object.
    
    Returns:
        The TenantContext.
    
    Raises:
        TenantContextMissingError: If tenant context is not present.
        HTTPException: If user is not an org admin.
    """
    context = require_tenant_context(request)
    if context.role != TenantRole.ORG_ADMIN:
        raise HTTPException(
            status_code=403,
            detail="This action requires organization admin privileges"
        )
    return context


def require_team_admin(request: Request) -> TenantContext:
    """
    Require that the user is at least a team admin.
    
    Args:
        request: The FastAPI request object.
    
    Returns:
        The TenantContext.
    
    Raises:
        TenantContextMissingError: If tenant context is not present.
        HTTPException: If user is not at least a team admin.
    """
    context = require_tenant_context(request)
    if context.role not in [TenantRole.ORG_ADMIN, TenantRole.TEAM_ADMIN]:
        raise HTTPException(
            status_code=403,
            detail="This action requires team admin privileges"
        )
    return context
