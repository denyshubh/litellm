# Requirements Document

## Introduction

This document specifies the requirements for reviewing and improving the custom enterprise implementation (litellm_custom_enterprise) by comparing it with the original BerriAI enterprise module (litellm_enterprise-0.1.27). The goal is to identify architectural mismatches, missing critical features, and integration issues that prevent the custom implementation from properly extending LiteLLM's core functionality.

The custom enterprise module was developed to add multi-tenant features, SSO integration, and enhanced billing capabilities. However, analysis reveals fundamental architectural differences that may cause integration problems, missing security features, and deviation from LiteLLM's extension patterns.

## Glossary

- **Original_Enterprise**: The official BerriAI enterprise module (litellm_enterprise-0.1.27)
- **Custom_Enterprise**: The custom implementation (litellm_custom_enterprise)
- **Hook_System**: LiteLLM's CustomLogger-based extension mechanism for intercepting requests
- **Callback_Controls**: Enterprise feature for dynamically disabling callbacks via headers
- **Managed_Files**: Enterprise system for unified file ID management across providers
- **Guardrails**: Security features including secret detection, content moderation
- **Middleware**: FastAPI middleware that runs at HTTP request/response level
- **CustomLogger**: LiteLLM's base class for logging and request interception hooks
- **Router**: LiteLLM's load balancing and fallback system
- **Prisma_Client**: Database ORM client used by LiteLLM proxy
- **LiteLLM_Core**: The main LiteLLM library that handles LLM provider integrations

## Requirements

### Requirement 1: Integration Pattern Analysis

**User Story:** As a developer, I want to understand how the original enterprise module integrates with LiteLLM core, so that I can identify integration pattern mismatches in the custom implementation.

#### Acceptance Criteria

1. THE System SHALL document the original enterprise's try/except import pattern used throughout LiteLLM core
2. THE System SHALL document the custom enterprise's explicit setup function pattern
3. THE System SHALL identify all locations where original enterprise uses seamless integration
4. THE System SHALL identify all locations where custom enterprise uses isolated integration
5. THE System SHALL analyze the impact of integration pattern differences on feature availability

### Requirement 2: Hook System Implementation

**User Story:** As a developer, I want the custom enterprise to implement a hook system equivalent to the original's _PROXY_LiteLLMManagedFiles, so that file management and request interception work correctly.

#### Acceptance Criteria

1. WHEN the custom enterprise processes requests, THE System SHALL intercept them using CustomLogger hooks
2. THE System SHALL extend CustomLogger for enterprise-specific request processing
3. THE System SHALL implement async_pre_call_hook for request transformation
4. THE System SHALL implement async_post_call_success_hook for response transformation
5. THE System SHALL implement async_filter_deployments for deployment selection
6. THE System SHALL implement async_pre_call_deployment_hook for deployment-specific modifications
7. THE System SHALL store hook instances in LiteLLM's callback system
8. IF the custom enterprise uses middleware instead of hooks, THEN THE System SHALL document the lifecycle differences

### Requirement 3: Callback Controls Implementation

**User Story:** As an API user, I want to dynamically disable specific callbacks via request headers, so that I can control logging and observability on a per-request basis.

#### Acceptance Criteria

1. WHEN a request includes the x-litellm-disable-callbacks header, THE System SHALL parse the comma-separated callback names
2. WHEN checking if a callback should run, THE System SHALL verify it is not in the disabled list
3. THE System SHALL support disabling callbacks by string name
4. THE System SHALL support disabling callbacks by CustomLogger class type
5. THE System SHALL check premium_user status before allowing dynamic callback disabling
6. THE System SHALL respect litellm.allow_dynamic_callback_disabling configuration
7. THE System SHALL support litellm_disabled_callbacks in request body as alternative to headers
8. THE System SHALL log when callbacks are disabled dynamically

### Requirement 4: Managed Files System

**User Story:** As a developer, I want unified file ID management across multiple LLM providers, so that files work consistently regardless of which provider handles the request.

#### Acceptance Criteria

1. WHEN a file is uploaded, THE System SHALL create unified file IDs that encode provider-specific file IDs
2. THE System SHALL store model_mappings that map unified_file_id to provider-specific file IDs
3. THE System SHALL store file objects in both cache and database
4. WHEN a request contains file references, THE System SHALL transform unified file IDs to provider-specific IDs
5. THE System SHALL support file operations (create, retrieve, delete, content, list) with unified IDs
6. THE System SHALL filter file listings to show only user-created files
7. THE System SHALL validate user access to files before operations
8. THE System SHALL support batch and fine-tuning job unified IDs
9. THE System SHALL handle storage backend files (S3, GCS) with base64 conversion for Vertex AI/Gemini

### Requirement 5: Logging Integration

**User Story:** As a developer, I want enterprise logging to integrate with LiteLLM's StandardLoggingPayloadSetup, so that enterprise metadata is included in all log events.

#### Acceptance Criteria

1. THE System SHALL extend StandardLoggingPayloadSetup with enterprise-specific fields
2. WHEN logging events occur, THE System SHALL include tenant_id in log payload
3. WHEN logging events occur, THE System SHALL include organization_id in log payload
4. WHEN logging events occur, THE System SHALL include cost_tracking_metadata in log payload
5. THE System SHALL integrate with LiteLLM's existing logging callbacks
6. THE System SHALL NOT create parallel logging systems
7. THE System SHALL use LiteLLM's verbose_logger for debug output

### Requirement 6: Guardrails Implementation

**User Story:** As a security administrator, I want secret detection and content moderation guardrails, so that sensitive data is protected and content policies are enforced.

#### Acceptance Criteria

1. THE System SHALL implement secret detection using detect-secrets library
2. WHEN secrets are detected in input, THE System SHALL redact them with [REDACTED]
3. THE System SHALL support 100+ secret types including API keys, tokens, and credentials
4. THE System SHALL extend CustomGuardrail base class
5. THE System SHALL implement Llama Guard integration for content moderation
6. THE System SHALL implement LLM Guard integration for advanced content filtering
7. THE System SHALL check user permissions before running guardrails
8. THE System SHALL allow disabling guardrails per user or key
9. THE System SHALL log when secrets are detected and redacted

### Requirement 7: Management Endpoint Extensions

**User Story:** As a developer, I want to extend existing LiteLLM management endpoints rather than create parallel endpoints, so that the system remains cohesive and maintainable.

#### Acceptance Criteria

1. THE System SHALL extend existing key management endpoints with enterprise features
2. THE System SHALL extend existing user management endpoints with enterprise features
3. THE System SHALL extend existing team management endpoints with enterprise features
4. THE System SHALL NOT create duplicate endpoints with /custom prefix
5. THE System SHALL use the same authentication and authorization as core endpoints
6. THE System SHALL maintain backward compatibility with non-enterprise deployments
7. THE System SHALL register extensions through enterprise_routes.py aggregation pattern

### Requirement 8: Router Registration Pattern

**User Story:** As a developer, I want a single enterprise_routes.py that aggregates all enterprise routers, so that router registration is simple and consistent.

#### Acceptance Criteria

1. THE System SHALL create a single enterprise_routes.py file
2. THE System SHALL use FastAPI APIRouter for route aggregation
3. THE System SHALL include all enterprise routers using router.include_router()
4. THE System SHALL export a single router instance for proxy_server.py registration
5. THE System SHALL NOT return a dictionary of routers
6. THE System SHALL follow the pattern: router.include_router(feature_router)

### Requirement 9: Configuration Pattern Alignment

**User Story:** As a developer, I want configuration to follow the EnterpriseProxyConfig pattern, so that configuration loading is consistent with LiteLLM's architecture.

#### Acceptance Criteria

1. THE System SHALL implement EnterpriseProxyConfig class with load methods
2. THE System SHALL implement load_enterprise_config() async method
3. THE System SHALL load configuration from general_settings dictionary
4. THE System SHALL support environment variable configuration
5. THE System SHALL NOT use dataclass for configuration
6. THE System SHALL integrate with proxy_server.py configuration loading
7. THE System SHALL support custom_auth_settings pattern

### Requirement 10: Database Schema Alignment

**User Story:** As a developer, I want the custom enterprise to use LiteLLM's existing database tables and add enterprise-specific tables, so that schema conflicts and migration issues are avoided.

#### Acceptance Criteria

1. THE System SHALL use LiteLLM's existing Prisma schema as base
2. THE System SHALL add enterprise-specific tables to the main schema.prisma
3. THE System SHALL NOT maintain a separate schema.prisma file
4. THE System SHALL use LiteLLM's existing tables (LiteLLM_UserTable, LiteLLM_TeamTable, etc.)
5. THE System SHALL add foreign key relationships to existing tables
6. THE System SHALL support Prisma migrations for schema changes
7. THE System SHALL document all new tables and fields

### Requirement 11: Middleware vs Hooks Decision

**User Story:** As a developer, I want to understand when to use middleware vs hooks, so that request processing happens at the correct lifecycle stage.

#### Acceptance Criteria

1. THE System SHALL document that middleware runs at HTTP request/response level
2. THE System SHALL document that hooks run at LiteLLM call level (after routing)
3. THE System SHALL use middleware for HTTP-level concerns (authentication, rate limiting)
4. THE System SHALL use hooks for LLM-level concerns (request transformation, logging)
5. THE System SHALL document that hooks have access to model, deployment, and routing information
6. THE System SHALL document that middleware runs before routing decisions
7. THE System SHALL use hooks for features that need provider-specific logic

### Requirement 12: Callback System Integration

**User Story:** As a developer, I want custom callbacks to integrate with LiteLLM's callback system, so that they receive all relevant events.

#### Acceptance Criteria

1. THE System SHALL register callbacks with litellm.callbacks list
2. THE System SHALL extend CustomLogger for callback implementation
3. THE System SHALL implement async_log_success_event for successful calls
4. THE System SHALL implement async_log_failure_event for failed calls
5. THE System SHALL implement async_log_stream_event for streaming calls
6. THE System SHALL receive StandardLoggingPayload with all call metadata
7. THE System SHALL NOT create parallel callback systems
8. THE System SHALL support callback controls for dynamic disabling

### Requirement 13: Email Notifications System

**User Story:** As an administrator, I want email notifications for important events, so that I am alerted to issues and threshold breaches.

#### Acceptance Criteria

1. THE System SHALL implement email notification endpoints
2. THE System SHALL support configurable SMTP settings
3. THE System SHALL send notifications for budget threshold breaches
4. THE System SHALL send notifications for rate limit violations
5. THE System SHALL send notifications for authentication failures
6. THE System SHALL support email templates for different event types
7. THE System SHALL integrate with existing user and team management

### Requirement 14: Audit Logging Endpoints

**User Story:** As a compliance officer, I want dedicated audit logging endpoints, so that I can query and export audit logs for compliance reporting.

#### Acceptance Criteria

1. THE System SHALL implement /audit/logs endpoint for querying audit logs
2. THE System SHALL implement /audit/export endpoint for exporting logs
3. THE System SHALL support filtering by date range, user, action type
4. THE System SHALL support pagination for large result sets
5. THE System SHALL include authentication and authorization checks
6. THE System SHALL store audit logs in database with retention policy
7. THE System SHALL support CSV and JSON export formats

### Requirement 15: Premium User Integration

**User Story:** As a developer, I want enterprise features to check premium_user status, so that features are only available to licensed users.

#### Acceptance Criteria

1. THE System SHALL check litellm.proxy.proxy_server.premium_user before enabling enterprise features
2. WHEN premium_user is False, THE System SHALL log warnings for enterprise-only features
3. WHEN premium_user is False, THE System SHALL disable callback controls
4. WHEN premium_user is False, THE System SHALL disable guardrails
5. THE System SHALL allow graceful degradation when premium features are unavailable
6. THE System SHALL document which features require premium license

### Requirement 16: Try/Except Import Pattern

**User Story:** As a developer, I want the custom enterprise to use try/except imports in LiteLLM core, so that integration is seamless and optional.

#### Acceptance Criteria

1. THE System SHALL use try/except blocks when importing enterprise modules in LiteLLM core
2. WHEN enterprise module is not installed, THE System SHALL continue with core functionality
3. THE System SHALL NOT require explicit setup calls in proxy_server.py
4. THE System SHALL register hooks automatically when imported
5. THE System SHALL follow the pattern used by original enterprise
6. THE System SHALL document integration points in LiteLLM core

### Requirement 17: Vector Store Extensions

**User Story:** As a developer, I want enterprise extensions for vector store operations, so that vector stores support multi-tenancy and access controls.

#### Acceptance Criteria

1. THE System SHALL extend vector store endpoints with tenant isolation
2. THE System SHALL validate user access to vector stores
3. THE System SHALL support organization-level vector store sharing
4. THE System SHALL track vector store usage and costs
5. THE System SHALL integrate with existing vector store implementation

### Requirement 18: Internal Usage Cache Integration

**User Story:** As a developer, I want to use LiteLLM's InternalUsageCache for caching, so that caching is consistent across the system.

#### Acceptance Criteria

1. THE System SHALL use InternalUsageCache for storing managed file mappings
2. THE System SHALL use InternalUsageCache for storing managed object mappings
3. THE System SHALL use async_set_cache and async_get_cache methods
4. THE System SHALL pass litellm_parent_otel_span for observability
5. THE System SHALL NOT create separate caching systems
6. THE System SHALL use Redis or in-memory cache as configured

### Requirement 19: Documentation and Migration Guide

**User Story:** As a developer, I want comprehensive documentation of architectural differences and a migration guide, so that I can update the custom implementation correctly.

#### Acceptance Criteria

1. THE System SHALL document all architectural differences between implementations
2. THE System SHALL provide step-by-step migration guide
3. THE System SHALL document breaking changes and their impact
4. THE System SHALL provide code examples for each integration pattern
5. THE System SHALL document testing strategy for migration
6. THE System SHALL prioritize fixes by impact (critical, high, medium, low)
7. THE System SHALL include rollback procedures

### Requirement 20: Feature Parity Analysis

**User Story:** As a product manager, I want a complete feature comparison matrix, so that I understand what features are missing or different in the custom implementation.

#### Acceptance Criteria

1. THE System SHALL create a feature comparison matrix
2. THE System SHALL identify features present in original but missing in custom
3. THE System SHALL identify features present in custom but not in original
4. THE System SHALL identify features implemented differently
5. THE System SHALL assess the impact of each difference
6. THE System SHALL recommend which features to adopt, modify, or remove
