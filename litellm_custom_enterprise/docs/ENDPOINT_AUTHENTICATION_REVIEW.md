# Custom Enterprise Endpoint Authentication Review

## Overview

This document provides a comprehensive review of all custom enterprise endpoints, their current authentication patterns, and recommendations for alignment with LiteLLM core authentication standards.

**Date**: 2026-01-25  
**Requirement**: 7.5 - Ensure consistent authentication with core endpoints

## Authentication Pattern Standards

### LiteLLM Core Pattern

LiteLLM core endpoints use the following authentication pattern:

```python
from litellm.proxy.auth.user_api_key_auth import user_api_key_auth, UserAPIKeyAuth

@router.post(
    "/endpoint",
    dependencies=[Depends(user_api_key_auth)],  # Enforces authentication
)
async def endpoint_handler(
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),  # Provides auth context
    # ... other parameters
):
    # Access user info from user_api_key_dict
    # - user_api_key_dict.user_id
    # - user_api_key_dict.user_role (PROXY_ADMIN, INTERNAL_USER, etc.)
    # - user_api_key_dict.team_id
    # - user_api_key_dict.permissions
```

**Key Components**:
1. `dependencies=[Depends(user_api_key_auth)]` - Enforces authentication at route level
2. `user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth)` - Provides authenticated user context
3. `UserAPIKeyAuth` object contains user_id, user_role, team_id, permissions, etc.

### Custom Enterprise Current Pattern

Custom enterprise endpoints currently use:

```python
def get_tenant_context_from_request(request: Request) -> Optional[TenantContext]:
    """Extract tenant context from request state."""
    return getattr(request.state, "tenant_context", None)

@router.post("/endpoint")
async def endpoint_handler(
    request: Request,
    # ... other parameters
):
    # Manual context extraction
    context = get_tenant_context_from_request(request)
    user_auth = getattr(request.state, "user_api_key_dict", None)
```

**Issues**:
1. No explicit authentication dependency at route level
2. Manual extraction of auth context from request.state
3. Inconsistent with core endpoint patterns
4. No automatic 401/403 responses for unauthenticated requests

## Endpoint Inventory

### 1. Multi-Tenant Endpoints (`multi_tenant/endpoints.py`)

#### Organization Endpoints

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/organization/new` | POST | Manual (request.state) | `user_api_key_auth` + Admin | Create org requires admin |
| `/custom/organization/{id}` | GET | Manual tenant check | `user_api_key_auth` | Validate org access |
| `/custom/organization/{id}` | PUT | Manual tenant check + role | `user_api_key_auth` + Org Admin | Update requires org admin |
| `/custom/organization/{id}` | DELETE | Manual | `user_api_key_auth` + Admin | Delete requires admin |
| `/custom/organization/list` | GET | Manual tenant filter | `user_api_key_auth` | Filter by user's org |

#### Team Endpoints

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/team/new` | POST | Manual tenant check + role | `user_api_key_auth` + Org Admin | Create team requires org admin |
| `/custom/team/{id}` | GET | Manual tenant check | `user_api_key_auth` | Validate team access |
| `/custom/team/{id}` | PUT | Manual tenant check + role | `user_api_key_auth` + Team Admin+ | Update requires team admin or higher |
| `/custom/team/{id}` | DELETE | Manual tenant check + role | `user_api_key_auth` + Org Admin | Delete requires org admin |
| `/custom/team/list` | GET | Manual tenant filter | `user_api_key_auth` | Filter by user's org |

#### Membership Endpoints

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/organization/{id}/member/add` | POST | Manual tenant check + role | `user_api_key_auth` + Org Admin | Add member requires org admin |
| `/custom/organization/{id}/member/{user_id}` | DELETE | Manual tenant check + role | `user_api_key_auth` + Org Admin | Remove member requires org admin |
| `/custom/organization/{id}/member/{user_id}/role` | PUT | Manual tenant check + role | `user_api_key_auth` + Org Admin | Update role requires org admin |
| `/custom/organization/{id}/members` | GET | Manual tenant check | `user_api_key_auth` | List members |
| `/custom/team/{id}/member/add` | POST | Manual tenant check + role | `user_api_key_auth` + Team Admin+ | Add member requires team admin+ |
| `/custom/team/{id}/member/{user_id}` | DELETE | Manual tenant check + role | `user_api_key_auth` + Team Admin+ | Remove member requires team admin+ |
| `/custom/team/{id}/members` | GET | Manual tenant check | `user_api_key_auth` | List members |
| `/custom/team/{id}/member/{user_id}/budget` | PUT | Manual tenant check + role | `user_api_key_auth` + Team Admin+ | Set budget requires team admin+ |

**Total**: 17 endpoints

### 2. Billing Endpoints (`billing/endpoints.py`)

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/costs/organization/{id}` | GET | Manual tenant check | `user_api_key_auth` | Validate org access |
| `/custom/costs/team/{id}` | GET | Manual | `user_api_key_auth` | Should validate team access |
| `/custom/costs/models/{org_id}` | GET | Manual tenant check | `user_api_key_auth` | Validate org access |
| `/custom/budgets/{type}/{id}` | GET | Manual | `user_api_key_auth` | Validate entity access |
| `/custom/budgets/{type}/{id}` | PUT | Manual tenant check + role | `user_api_key_auth` + Org Admin | Set budget requires org admin |
| `/custom/reports/organization/{id}` | POST | Manual tenant check | `user_api_key_auth` | Validate org access |
| `/custom/reports/organization/{id}/export` | GET | Manual tenant check | `user_api_key_auth` | Validate org access |
| `/custom/reports/team/{id}` | POST | Manual | `user_api_key_auth` | Should validate team access |

**Total**: 8 endpoints

### 3. Audit Endpoints (`audit/endpoints.py`)

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/audit-logs` | GET | Manual tenant check + role | `user_api_key_auth` + Org Admin | Query logs requires org admin |
| `/custom/audit-logs/{id}` | GET | Manual tenant check + role | `user_api_key_auth` + Org Admin | Get entry requires org admin |

**Total**: 2 endpoints

### 4. Dashboard Endpoints (`dashboard/endpoints.py`)

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/dashboard/summary` | GET | Manual tenant check | `user_api_key_auth` | Validate org/team access |
| `/custom/dashboard/time-series` | GET | Manual tenant check | `user_api_key_auth` | Validate org/team access |
| `/custom/dashboard/models` | GET | Manual tenant check | `user_api_key_auth` | Validate org/team access |
| `/custom/dashboard/teams` | GET | Manual tenant check + role | `user_api_key_auth` | Org admins/team admins only |
| `/custom/dashboard/users` | GET | Manual tenant check | `user_api_key_auth` | Validate org/team access |
| `/custom/dashboard/export` | GET | Manual tenant check | `user_api_key_auth` | Validate org/team access |

**Total**: 6 endpoints

### 5. Rate Limiting Endpoints (`rate_limiting/endpoints.py`)

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/rate-limits/{type}/{id}` | GET | Manual | `user_api_key_auth` | Should validate entity access |
| `/custom/rate-limits/{type}/{id}` | PUT | Manual tenant check + role | `user_api_key_auth` + Org Admin | Set limits requires org admin |
| `/custom/rate-limits/{type}/{id}/status` | GET | Manual | `user_api_key_auth` | Should validate entity access |
| `/custom/rate-limits/{type}/{id}` | DELETE | Manual tenant check + role | `user_api_key_auth` + Org Admin | Delete limits requires org admin |

**Total**: 4 endpoints

### 6. Secret Management Endpoints (`secrets/endpoints.py`)

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/secrets` | GET | Manual tenant check | `user_api_key_auth` | List secrets for org |
| `/custom/secrets/{name}` | GET | Manual tenant check | `user_api_key_auth` | Get metadata for org |
| `/custom/secrets/{name}/value` | GET | Manual tenant check + role | `user_api_key_auth` + Admin | Get value requires admin |
| `/custom/secrets` | POST | Manual tenant check + role | `user_api_key_auth` + Admin | Create/update requires admin |
| `/custom/secrets/{name}/rotate` | POST | Manual tenant check + role | `user_api_key_auth` + Admin | Rotate requires admin |
| `/custom/secrets/{name}` | DELETE | Manual tenant check + role | `user_api_key_auth` + Admin | Delete requires admin |

**Total**: 6 endpoints

### 7. Authentication Endpoints (`auth/endpoints.py`)

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/sso/login` | GET | None | None | Public SSO initiation |
| `/custom/sso/callback` | GET | None | None | Public SSO callback |
| `/custom/sso/logout` | POST | Manual | `user_api_key_auth` | Logout requires auth |
| `/custom/sso/refresh` | POST | None | None | Public token refresh |
| `/custom/ad-mappings` | POST | Manual tenant check + role | `user_api_key_auth` + Org Admin | Create mapping requires org admin |
| `/custom/ad-mappings` | GET | Manual tenant check | `user_api_key_auth` | List mappings for org |
| `/custom/ad-mappings/{id}` | DELETE | Manual tenant check + role | `user_api_key_auth` + Org Admin | Delete mapping requires org admin |

**Total**: 7 endpoints

### 8. Health Endpoints (`common/health.py`)

| Endpoint | Method | Current Auth | Required Auth | Notes |
|----------|--------|--------------|---------------|-------|
| `/custom/health` | GET | None | None | Public health check |
| `/custom/health/liveness` | GET | None | None | Public liveness probe |
| `/custom/health/readiness` | GET | None | None | Public readiness probe |
| `/custom/health/database` | GET | None | Optional `user_api_key_auth` | Could be admin-only |
| `/custom/health/redis` | GET | None | Optional `user_api_key_auth` | Could be admin-only |

**Total**: 5 endpoints

## Summary Statistics

- **Total Endpoints**: 55
- **Endpoints Requiring Authentication**: 47 (85%)
- **Public Endpoints**: 8 (15%)
- **Endpoints with Manual Auth**: 47 (100% of authenticated)
- **Endpoints with Proper Auth Dependencies**: 0 (0%)

## Authentication Requirements by Role

### No Authentication Required (8 endpoints)
- SSO login/callback/refresh (3)
- Health checks (5)

### Any Authenticated User (23 endpoints)
- Organization GET, List
- Team GET, List
- Organization members list
- Team members list
- Billing costs queries
- Budget status queries
- Dashboard summary/time-series/models/users
- Audit log queries (with org admin check)
- Rate limit status queries
- Secret list/metadata

### Organization Admin Required (18 endpoints)
- Organization CREATE, UPDATE, DELETE
- Team CREATE, DELETE
- Organization member ADD, REMOVE, UPDATE_ROLE
- Budget SET
- Rate limit SET, DELETE
- Secret CREATE, UPDATE, ROTATE, DELETE
- AD mapping CREATE, DELETE
- Audit log access

### Team Admin or Higher Required (6 endpoints)
- Team UPDATE
- Team member ADD, REMOVE
- Team member budget SET
- Dashboard teams view

## Recommendations

### 1. Add Authentication Dependencies

**Priority**: HIGH  
**Impact**: Security, Consistency

Add `dependencies=[Depends(user_api_key_auth)]` to all authenticated endpoints:

```python
from litellm.proxy.auth.user_api_key_auth import user_api_key_auth, UserAPIKeyAuth

@router.post(
    "/custom/organization/new",
    dependencies=[Depends(user_api_key_auth)],  # ADD THIS
    response_model=OrganizationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    data: CreateOrganizationRequest,
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),  # ADD THIS
    # Remove: request: Request
):
    # Use user_api_key_dict instead of manual extraction
    created_by = user_api_key_dict.user_id
```

### 2. Replace Manual Context Extraction

**Priority**: HIGH  
**Impact**: Code Quality, Maintainability

Replace all instances of:
```python
user_auth = getattr(request.state, "user_api_key_dict", None)
created_by = getattr(user_auth, "user_id", "system") if user_auth else "system"
```

With:
```python
created_by = user_api_key_dict.user_id
```

### 3. Use Core Permission Checks

**Priority**: MEDIUM  
**Impact**: Consistency

Replace custom role checks with LiteLLM's permission system:

```python
# Current
if context.role != TenantRole.ORG_ADMIN:
    raise HTTPException(status_code=403, detail="Org admin required")

# Recommended
from litellm.proxy.management_endpoints.common_utils import _user_has_admin_view

if not _user_has_admin_view(user_api_key_dict):
    raise HTTPException(status_code=403, detail="Admin privileges required")
```

### 4. Maintain Tenant Context for Multi-Tenancy

**Priority**: HIGH  
**Impact**: Multi-Tenant Isolation

Keep tenant context extraction for multi-tenant features, but combine with core auth:

```python
@router.post(
    "/custom/organization/new",
    dependencies=[Depends(user_api_key_auth)],
)
async def create_organization(
    data: CreateOrganizationRequest,
    request: Request,  # Keep for tenant context
    user_api_key_dict: UserAPIKeyAuth = Depends(user_api_key_auth),  # Add for auth
):
    # Extract tenant context (custom enterprise feature)
    context = get_tenant_context_from_request(request)
    
    # Use core auth for user info
    created_by = user_api_key_dict.user_id
    
    # Validate tenant access if context exists
    if context and context.organization_id != data.organization_id:
        raise HTTPException(status_code=403, detail="Access denied")
```

### 5. Document Public Endpoints

**Priority**: LOW  
**Impact**: Documentation

Clearly document which endpoints are intentionally public:
- SSO endpoints (login, callback, refresh)
- Health check endpoints (liveness, readiness)

### 6. Add Rate Limiting

**Priority**: MEDIUM  
**Impact**: Security

Consider adding rate limiting to public endpoints to prevent abuse.

## Implementation Plan

### Phase 1: Core Authentication (High Priority)
1. Add `user_api_key_auth` dependency to all authenticated endpoints
2. Replace manual `user_api_key_dict` extraction with dependency injection
3. Update all endpoints to use `UserAPIKeyAuth` parameter

### Phase 2: Permission Checks (Medium Priority)
1. Replace custom role checks with core permission utilities
2. Standardize admin checks across all endpoints
3. Add proper 403 responses for unauthorized access

### Phase 3: Testing (High Priority)
1. Add authentication tests for all endpoints
2. Test unauthorized access scenarios
3. Test role-based access control
4. Test tenant isolation

### Phase 4: Documentation (Low Priority)
1. Document authentication requirements for each endpoint
2. Update API documentation with auth examples
3. Document public vs authenticated endpoints

## Compliance Checklist

- [ ] All authenticated endpoints use `dependencies=[Depends(user_api_key_auth)]`
- [ ] All authenticated endpoints have `user_api_key_dict: UserAPIKeyAuth` parameter
- [ ] No manual extraction of `user_api_key_dict` from `request.state`
- [ ] Permission checks use core utilities where applicable
- [ ] Tenant isolation checks are preserved
- [ ] Public endpoints are clearly documented
- [ ] All endpoints have authentication tests
- [ ] API documentation is updated

## Notes

- **Backward Compatibility**: Adding authentication dependencies may break existing clients that don't provide auth tokens. Consider deprecation period.
- **Tenant Context**: The custom `TenantContext` system should be preserved for multi-tenant features, but combined with core authentication.
- **Testing**: Comprehensive authentication testing is critical before deployment.
- **Documentation**: Update all API documentation to reflect authentication requirements.

## References

- LiteLLM Core Auth: `litellm/proxy/auth/user_api_key_auth.py`
- Core Management Endpoints: `litellm/proxy/management_endpoints/`
- Custom Enterprise Endpoints: `litellm_custom_enterprise/*/endpoints.py`
- Requirement 7.5: "Ensure consistent authentication with core endpoints"
