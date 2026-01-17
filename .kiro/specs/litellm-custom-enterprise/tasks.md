# Implementation Plan: LiteLLM Custom Enterprise Module

## Overview

This implementation plan breaks down the custom enterprise module into discrete coding tasks. The module is implemented in Python, following LiteLLM's existing patterns for proxy extensions, authentication, and database access.

## Tasks

- [x] 1. Set up project structure and core types
  - [x] 1.1 Create module directory structure and __init__.py files
    - Create `litellm_custom_enterprise/` directory with subdirectories: `multi_tenant/`, `auth/`, `billing/`, `secrets/`, `rate_limiting/`, `audit/`, `dashboard/`, `types/`, `db/`
    - Create `__init__.py` files for each module
    - Create `pyproject.toml` for the enterprise module package
    - _Requirements: 20.1, 20.7_

  - [x] 1.2 Define core type definitions in `types/` module
    - Create `types/multi_tenant.py` with TenantContext, TenantRole, OrganizationSettings models
    - Create `types/auth.py` with EntraTokenClaims, Permission enum, RBAC types
    - Create `types/billing.py` with BudgetCheckResult, BudgetStatus, BudgetPeriod types
    - Create `types/common.py` with EnterpriseErrorResponse and shared types
    - _Requirements: 1.1, 2.1, 3.1, 4.1_

  - [ ]* 1.3 Write unit tests for type definitions
    - Test Pydantic model validation
    - Test enum values and conversions
    - _Requirements: 1.1, 2.1_

- [x] 2. Implement database schema extensions
  - [x] 2.1 Create Prisma schema extensions in `db/schema.prisma`
    - Define LiteLLM_EnterpriseOrgSettings model
    - Define LiteLLM_ADGroupMapping model
    - Define LiteLLM_RateLimitConfig model
    - Define LiteLLM_SecretMetadata model
    - Define LiteLLM_EnterpriseAuditLog model
    - Add indexes for query performance
    - _Requirements: 21.1, 21.2, 21.3_

  - [x] 2.2 Create database migration files
    - Generate Prisma migration for new tables
    - Create migration script for existing data compatibility
    - _Requirements: 21.4, 21.5_

- [x] 3. Checkpoint - Verify schema setup
  - Ensure migrations run successfully, ask the user if questions arise.

- [x] 4. Implement multi-tenant foundation
  - [x] 4.1 Implement OrganizationManager in `multi_tenant/manager.py`
    - Implement create_organization with budget creation
    - Implement get_organization, update_organization, delete_organization
    - Implement list_organizations with filters
    - Implement cascade delete logic for teams/users/keys
    - _Requirements: 1.1, 1.2, 1.4, 1.5, 1.6_

  - [ ]* 4.2 Write property test for organization CRUD round-trip
    - **Property 1: Organization CRUD Round-Trip**
    - **Validates: Requirements 1.1, 1.2**

  - [ ]* 4.3 Write property test for cascade delete completeness
    - **Property 3: Cascade Delete Completeness**
    - **Validates: Requirements 1.5**

  - [x] 4.4 Implement TeamManager in `multi_tenant/manager.py`
    - Implement create_team with organization validation
    - Implement team CRUD operations
    - Implement team member management
    - Implement inheritance from organization settings
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6_

  - [ ]* 4.5 Write property test for team organization constraint
    - **Property 2: Team Organization Constraint**
    - **Validates: Requirements 2.2**

  - [x] 4.6 Implement TenantUserManager in `multi_tenant/manager.py`
    - Implement user-organization membership management
    - Implement user-team membership management
    - Implement role assignment at org and team levels
    - Implement spend tracking per team context
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

  - [x] 4.7 Implement TenantMiddleware in `multi_tenant/middleware.py`
    - Implement tenant context extraction from UserAPIKeyAuth
    - Implement tenant filter injection for database queries
    - Implement cross-tenant access validation
    - Implement security violation logging
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

  - [ ]* 4.8 Write property test for tenant context extraction
    - **Property 4: Tenant Context Extraction**
    - **Validates: Requirements 4.1, 4.2**

  - [ ]* 4.9 Write property test for tenant isolation enforcement
    - **Property 5: Tenant Isolation Enforcement**
    - **Validates: Requirements 4.3, 4.4, 4.5, 4.6**

  - [x] 4.10 Implement multi-tenant REST API endpoints in `multi_tenant/endpoints.py`
    - Implement /custom/organization/* endpoints
    - Implement /custom/team/* endpoints
    - Implement /custom/membership/* endpoints
    - Wire endpoints to FastAPI router
    - _Requirements: 1.7, 2.7, 3.7_

- [x] 5. Checkpoint - Verify multi-tenant foundation
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Implement Microsoft Entra ID SSO authentication
  - [x] 6.1 Implement EntraSSOHandler in `auth/entra_sso.py`
    - Implement JWKS fetching and caching
    - Implement JWT token validation with signature verification
    - Implement claim extraction (sub, email, name, groups)
    - Implement token expiration and audience validation
    - Implement OAuth2 authorization URL generation
    - Implement authorization code exchange
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_

  - [ ]* 6.2 Write property test for JWT validation
    - **Property 6: JWT Token Validation**
    - **Validates: Requirements 5.2, 5.3, 5.5**

  - [x] 6.3 Implement token caching in EntraSSOHandler
    - Implement cache for validated tokens with TTL
    - Implement cache invalidation on token refresh
    - _Requirements: 5.7_

  - [ ]* 6.4 Write property test for token cache consistency
    - **Property 7: Token Cache Consistency**
    - **Validates: Requirements 5.7**

  - [x] 6.5 Implement ADGroupMapper in `auth/ad_groups.py`
    - Implement group claim extraction from tokens
    - Implement group-to-role mapping with priority
    - Implement group-to-team mapping
    - Implement wildcard/pattern matching for groups
    - Implement automatic membership sync on authentication
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7_

  - [ ]* 6.6 Write property test for AD group to role mapping
    - **Property 8: AD Group to Role Mapping**
    - **Validates: Requirements 6.1, 6.2, 6.4, 6.5**

  - [ ]* 6.7 Write property test for AD group to team mapping
    - **Property 9: AD Group to Team Mapping**
    - **Validates: Requirements 6.3, 6.7**

  - [ ]* 6.8 Write property test for wildcard group matching
    - **Property 10: Wildcard Group Matching**
    - **Validates: Requirements 6.6**

  - [x] 6.9 Implement RBACManager in `auth/rbac.py`
    - Define Permission enum with all permissions
    - Define ROLE_PERMISSIONS mapping
    - Implement has_permission check
    - Implement resource access validation
    - _Requirements: 2.6, 3.2_

  - [x] 6.10 Implement auth REST API endpoints in `auth/endpoints.py`
    - Implement /custom/sso/login endpoint
    - Implement /custom/sso/callback endpoint
    - Implement /custom/sso/logout endpoint
    - Implement /custom/ad-mappings/* endpoints
    - _Requirements: 5.1, 6.5_

- [x] 7. Checkpoint - Verify authentication module
  - Ensure all tests pass, ask the user if questions arise.

- [x] 8. Implement cost tracking and budget management
  - [x] 8.1 Implement CostTracker callback in `billing/cost_tracker.py`
    - Extend CustomLogger base class
    - Implement async_log_success_event for cost recording
    - Implement cost calculation from token usage
    - Implement multi-level cost attribution (org, team, user, key)
    - Implement daily spend table updates
    - _Requirements: 8.1, 8.3, 8.5, 8.6_

  - [ ]* 8.2 Write property test for cost attribution completeness
    - **Property 11: Cost Attribution Completeness**
    - **Validates: Requirements 8.1, 8.3, 8.5, 8.6**

  - [x] 8.3 Implement CostAggregator in `billing/cost_tracker.py`
    - Implement get_organization_costs with time grouping
    - Implement get_team_costs with time grouping
    - Implement get_model_breakdown
    - Implement tag-based cost queries
    - _Requirements: 8.2, 8.4_

  - [ ]* 8.4 Write property test for cost aggregation accuracy
    - **Property 12: Cost Aggregation Accuracy**
    - **Validates: Requirements 8.2**

  - [x] 8.5 Implement BudgetManager in `billing/budget_manager.py`
    - Implement check_budget for all entity levels
    - Implement soft limit detection and alerting
    - Implement hard limit enforcement
    - Implement budget period calculation and reset
    - Implement budget configuration CRUD
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6_

  - [ ]* 8.6 Write property test for budget soft limit behavior
    - **Property 13: Budget Soft Limit Behavior**
    - **Validates: Requirements 9.2, 9.5**

  - [ ]* 8.7 Write property test for budget hard limit enforcement
    - **Property 14: Budget Hard Limit Enforcement**
    - **Validates: Requirements 9.3, 9.6**

  - [ ]* 8.8 Write property test for budget period reset
    - **Property 15: Budget Period Reset**
    - **Validates: Requirements 9.4**

  - [x] 8.9 Implement ReportGenerator in `billing/reports.py`
    - Implement cost report generation by entity
    - Implement CSV export format
    - Implement JSON export format
    - Implement date range filtering
    - _Requirements: 10.1, 10.2, 10.3, 10.6_

  - [x] 8.10 Implement billing REST API endpoints in `billing/endpoints.py`
    - Implement /custom/costs/* endpoints
    - Implement /custom/budgets/* endpoints
    - Implement /custom/reports/* endpoints
    - _Requirements: 8.7, 9.7, 10.7_

- [x] 9. Checkpoint - Verify billing module
  - Ensure all tests pass, ask the user if questions arise.

- [x] 10. Implement rate limiting
  - [x] 10.1 Implement RateLimiter in `rate_limiting/limiter.py`
    - Implement sliding window algorithm with Redis
    - Implement RPM limit checking and enforcement
    - Implement TPM limit checking and enforcement
    - Implement rate limit header generation
    - _Requirements: 11.1, 11.2, 11.4, 11.5, 11.6_

  - [ ]* 10.2 Write property test for RPM enforcement
    - **Property 16: Rate Limit RPM Enforcement**
    - **Validates: Requirements 11.1, 11.4**

  - [ ]* 10.3 Write property test for TPM enforcement
    - **Property 17: Rate Limit TPM Enforcement**
    - **Validates: Requirements 11.2**

  - [ ]* 10.4 Write property test for rate limit headers
    - **Property 18: Rate Limit Headers**
    - **Validates: Requirements 11.5**

  - [x] 10.5 Implement RateLimitMiddleware in `rate_limiting/middleware.py`
    - Implement middleware for automatic rate limit checking
    - Implement multi-level rate limit enforcement (org, team, user, key)
    - Implement 429 response with headers
    - _Requirements: 11.1, 11.2, 11.4_

  - [x] 10.6 Implement rate limit REST API endpoints in `rate_limiting/endpoints.py`
    - Implement /custom/rate-limits/* endpoints for configuration
    - Implement /custom/rate-limits/status endpoint
    - _Requirements: 11.7_

- [x] 11. Checkpoint - Verify rate limiting module
  - Ensure all tests pass, ask the user if questions arise.

- [x] 12. Implement audit logging
  - [x] 12.1 Implement AuditLogger in `audit/logger.py`
    - Implement log method for general audit entries
    - Implement log_authentication for auth events
    - Implement log_secret_access for secret operations
    - Implement sensitive field sanitization
    - Implement client IP extraction
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5_

  - [ ]* 12.2 Write property test for audit log completeness
    - **Property 19: Audit Log Completeness**
    - **Validates: Requirements 12.1, 12.4, 12.5**

  - [ ]* 12.3 Write property test for authentication event logging
    - **Property 20: Authentication Event Logging**
    - **Validates: Requirements 12.2**

  - [ ]* 12.4 Write property test for security violation logging
    - **Property 21: Security Violation Logging**
    - **Validates: Requirements 12.3**

  - [x] 12.5 Implement AuditQueryService in `audit/logger.py`
    - Implement query_logs with filters
    - Implement pagination support
    - Implement date range filtering
    - _Requirements: 12.7_

  - [x] 12.6 Implement retention policy handler
    - Implement configurable retention periods
    - Implement cleanup job for old entries
    - _Requirements: 12.6_

  - [x] 12.7 Implement audit REST API endpoints in `audit/endpoints.py`
    - Implement /custom/audit-logs endpoint with query params
    - Implement /custom/audit-logs/{id} endpoint
    - _Requirements: 12.7_

- [x] 13. Checkpoint - Verify audit logging module
  - Ensure all tests pass, ask the user if questions arise.

- [x] 14. Implement secret management
  - [x] 14.1 Implement TenantSecretManager base class in `secrets/base.py`
    - Define abstract interface for read, write, delete, list, rotate
    - Implement tenant path generation
    - _Requirements: 15.1, 15.2_

  - [x] 14.2 Implement AWSSecretsManagerTenant in `secrets/aws_secrets.py`
    - Implement read_secret with tenant isolation
    - Implement write_secret with tenant isolation
    - Implement delete_secret
    - Implement list_secrets (metadata only)
    - Implement rotate_secret with versioning
    - Implement IAM role-based authentication
    - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5_

  - [x] 14.3 Implement HashiCorpVaultTenant in `secrets/hashicorp_vault.py`
    - Implement read_secret with tenant isolation
    - Implement write_secret with tenant isolation
    - Implement delete_secret
    - Implement list_secrets
    - Implement rotate_secret
    - Implement token and AppRole authentication
    - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5_

  - [ ]* 14.4 Write property test for secret round-trip with tenant isolation
    - **Property 22: Secret Round-Trip with Tenant Isolation**
    - **Validates: Requirements 13.1, 13.2, 14.1, 14.2, 15.1, 15.2**

  - [ ]* 14.5 Write property test for secret access audit trail
    - **Property 23: Secret Access Audit Trail**
    - **Validates: Requirements 13.5, 14.5, 15.6**

  - [x] 14.6 Implement SecretManagerFactory in `secrets/base.py`
    - Implement factory method for creating secret managers
    - Support AWS and Vault types
    - _Requirements: 15.7_

  - [x] 14.7 Implement secret caching with TTL
    - Implement cache layer for secret reads
    - Implement cache invalidation on write/rotate
    - _Requirements: 13.6, 14.6_

  - [x] 14.8 Implement secret REST API endpoints in `secrets/endpoints.py`
    - Implement /custom/secrets/* endpoints
    - Implement proper authorization checks
    - _Requirements: 15.6_

- [x] 15. Checkpoint - Verify secret management module
  - Ensure all tests pass, ask the user if questions arise.

- [x] 16. Implement dashboard API
  - [x] 16.1 Implement MetricsService in `dashboard/metrics.py`
    - Implement get_usage_summary for dashboard cards
    - Implement get_time_series for charts
    - Implement get_model_breakdown for pie charts
    - Implement get_team_comparison for bar charts
    - Implement get_user_leaderboard
    - _Requirements: 16.1, 16.2, 16.3, 16.4_

  - [ ]* 16.2 Write property test for dashboard metrics tenant filtering
    - **Property 24: Dashboard Metrics Tenant Filtering**
    - **Validates: Requirements 16.7**

  - [ ]* 16.3 Write property test for metrics aggregation consistency
    - **Property 25: Metrics Aggregation Consistency**
    - **Validates: Requirements 16.1, 16.2**

  - [x] 16.4 Implement data export functionality
    - Implement CSV generation
    - Implement JSON export
    - Implement streaming response for large exports
    - _Requirements: 16.6_

  - [x] 16.5 Implement dashboard REST API endpoints in `dashboard/endpoints.py`
    - Implement /custom/dashboard/summary endpoint
    - Implement /custom/dashboard/time-series endpoint
    - Implement /custom/dashboard/models endpoint
    - Implement /custom/dashboard/teams endpoint
    - Implement /custom/dashboard/export endpoint
    - _Requirements: 16.5_

- [x] 17. Checkpoint - Verify dashboard API module
  - Ensure all tests pass, ask the user if questions arise.

- [x] 18. Implement error handling and resilience
  - [x] 18.1 Implement CircuitBreaker in `common/resilience.py`
    - Implement circuit states (closed, open, half-open)
    - Implement failure counting and threshold
    - Implement recovery timeout
    - Implement fallback support
    - _Requirements: 22.2_

  - [x] 18.2 Implement RetryPolicy in `common/resilience.py`
    - Implement exponential backoff
    - Implement jitter
    - Implement configurable retry exceptions
    - _Requirements: 22.6_

  - [ ]* 18.3 Write property test for error handling graceful degradation
    - **Property 26: Error Handling Graceful Degradation**
    - **Validates: Requirements 22.1, 22.4, 22.5**

  - [x] 18.4 Implement health check endpoints
    - Implement /custom/health endpoint
    - Check database connectivity
    - Check Redis connectivity
    - Check external service status
    - _Requirements: 22.7_

- [x] 19. Implement module integration with LiteLLM proxy
  - [x] 19.1 Create enterprise module loader
    - Implement module initialization function
    - Implement configuration validation
    - Implement dependency checking
    - _Requirements: 20.5, 20.6_

  - [x] 19.2 Implement middleware registration
    - Register TenantMiddleware with FastAPI app
    - Register RateLimitMiddleware with FastAPI app
    - Configure middleware order
    - _Requirements: 20.1_

  - [x] 19.3 Implement callback registration
    - Register CostTracker as custom callback
    - Register AuditLogger hooks
    - _Requirements: 20.2_

  - [x] 19.4 Implement router registration
    - Register all enterprise API routers
    - Configure route prefixes
    - _Requirements: 20.3_

  - [x] 19.5 Create configuration interface
    - Define enterprise config schema
    - Implement config loading from YAML
    - Implement environment variable support
    - _Requirements: 20.7_

- [x] 20. Checkpoint - Verify integration
  - Ensure all tests pass, ask the user if questions arise.

- [ ]* 21. Implement SCIM provisioning (optional)
  - [ ]* 21.1 Implement SCIM user resource endpoints in `auth/scim.py`
    - Implement POST /scim/v2/Users for user creation
    - Implement GET /scim/v2/Users/{id} for user retrieval
    - Implement PATCH /scim/v2/Users/{id} for user updates
    - Implement DELETE /scim/v2/Users/{id} for user deletion
    - Implement GET /scim/v2/Users for user listing with filters
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7_

  - [ ]* 21.2 Implement SCIM attribute mapping
    - Map SCIM user attributes to internal user model
    - Handle group membership from SCIM
    - _Requirements: 7.6_

- [x] 22. Final checkpoint - Complete integration testing
  - Run full test suite
  - Verify all property tests pass
  - Ensure all endpoints are accessible
  - Ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties
- Unit tests validate specific examples and edge cases
- The implementation follows LiteLLM's existing patterns for proxy extensions
- All code should use proper type hints and be compatible with Pydantic v1 and v2
