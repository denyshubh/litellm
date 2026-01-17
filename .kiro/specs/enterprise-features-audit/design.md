# Enterprise Features Audit - Design

## Overview
This document provides a comprehensive mapping of all enterprise features in the LiteLLM repository, their locations, and usage patterns throughout the codebase.

## Architecture

### Enterprise Code Organization
```
enterprise/
├── LICENSE.md                          # BerriAI Enterprise License
├── README.md                           # Enterprise features overview
├── enterprise_hooks/                   # Enterprise-specific hooks
│   ├── aporia_ai.py
│   ├── banned_keywords.py
│   ├── blocked_user_list.py
│   ├── google_text_moderation.py
│   └── openai_moderation.py
├── enterprise_ui/                      # Enterprise UI customizations
├── litellm_enterprise/                 # Main enterprise module
│   ├── enterprise_callbacks/           # Enterprise callback implementations
│   │   ├── callback_controls.py        # Dynamic callback disabling
│   │   ├── llama_guard.py
│   │   ├── llm_guard.py
│   │   ├── secret_detection.py
│   │   ├── pagerduty/                  # PagerDuty alerting
│   │   ├── send_emails/                # Email notification system
│   │   │   ├── base_email.py
│   │   │   ├── resend_email.py
│   │   │   ├── sendgrid_email.py
│   │   │   ├── smtp_email.py
│   │   │   └── endpoints.py
│   │   └── secrets_plugins/
│   ├── integrations/
│   │   └── custom_guardrail.py         # Enterprise guardrail integration
│   ├── litellm_core_utils/
│   │   └── litellm_logging.py          # Enterprise logging enhancements
│   ├── proxy/                          # Enterprise proxy features
│   │   ├── auth/                       # Authentication enhancements
│   │   │   ├── custom_sso_handler.py
│   │   │   ├── route_checks.py
│   │   │   └── user_api_key_auth.py
│   │   ├── common_utils/
│   │   │   ├── check_batch_cost.py
│   │   │   └── check_responses_cost.py
│   │   ├── hooks/
│   │   │   └── managed_files.py        # Managed files handling
│   │   ├── management_endpoints/       # Enterprise management endpoints
│   │   │   ├── key_management_endpoints.py
│   │   │   └── internal_user_endpoints.py
│   │   ├── vector_stores/              # Vector store management
│   │   ├── audit_logging_endpoints.py  # Audit logging
│   │   ├── enterprise_routes.py        # Enterprise API routes
│   │   ├── proxy_server.py             # Enterprise proxy config
│   │   └── utils.py
│   └── types/                          # Enterprise type definitions
│       ├── enterprise_callbacks/
│       └── proxy/
└── cloudformation_stack/               # AWS CloudFormation templates
```

### Integration Pattern
Enterprise features are integrated into the open-source codebase using a **conditional import pattern**:

```python
try:
    from litellm_enterprise.module import EnterpriseFeature
except ImportError:
    # Graceful degradation - feature not available
    pass
```

### License Checking
The `premium_user` flag is set globally in `litellm/proxy/proxy_server.py` based on:
1. `LITELLM_LICENSE` environment variable
2. License validation via `LicenseCheck` class in `litellm/proxy/auth/litellm_license.py`

## Enterprise Features Catalog

### 1. Proxy Server Core Features

#### 1.1 Audit Logging
- **Location**: `enterprise/litellm_enterprise/proxy/audit_logging_endpoints.py`
- **Description**: Tracks all administrative actions on the proxy server
- **Usage**: 
  - Enabled via `litellm.store_audit_logs = True`
  - Used in: `litellm/proxy/management_endpoints/` (team, key, user endpoints)
  - Requires: `premium_user = True`
- **Integration**: Conditional audit log creation after validation passes

#### 1.2 SCIM v2 Endpoints
- **Location**: `litellm/proxy/management_endpoints/scim/scim_v2.py`
- **Description**: System for Cross-domain Identity Management v2 for enterprise user/team provisioning
- **Usage**: 
  - Requires: `premium_user = True`
  - Dependency: `_premium_user_check` decorator
  - Provides: `/scim/v2/*` endpoints
- **Integration**: Conditional router inclusion based on premium_user

#### 1.3 Custom Branding
- **Location**: `litellm/proxy/proxy_server.py` (lines 573-582)
- **Description**: Allows customization of API documentation title and description
- **Usage**:
  - Environment variables: `DOCS_TITLE`, `DOCS_DESCRIPTION`
  - Only applied when `premium_user = True`
  - Affects: OpenAPI documentation display
- **Integration**: Conditional assignment at proxy startup

#### 1.4 Managed Files
- **Location**: `enterprise/litellm_enterprise/proxy/hooks/managed_files.py`
- **Description**: Handles file management for background/queued responses
- **Usage**:
  - Used in: `litellm/proxy/response_api_endpoints/endpoints.py`
  - Triggered for: `background=true` and status in ["queued", "in_progress"]
- **Integration**: Conditional import and instantiation

### 2. Authentication & Authorization

#### 2.1 SSO (Single Sign-On)
- **Location**: `litellm/proxy/management_endpoints/ui_sso.py`
- **Description**: Enterprise SSO with Microsoft, Google, or generic OIDC providers
- **Usage**:
  - Requires: `premium_user = True` (or free tier limited to 5 users)
  - Environment variables: `MICROSOFT_CLIENT_ID`, `GOOGLE_CLIENT_ID`, `GENERIC_CLIENT_ID`
  - Enforced in: `_setup_sso_handler()` and `login()` functions
- **Integration**: Premium user check with fallback to free tier limits

#### 2.2 Custom SSO Handler
- **Location**: `enterprise/litellm_enterprise/proxy/auth/custom_sso_handler.py`
- **Description**: Enterprise-specific SSO handler implementation
- **Usage**:
  - Used in: `litellm/proxy/management_endpoints/ui_sso.py`
  - Requires: `user_custom_ui_sso_sign_in_handler` configuration
- **Integration**: Conditional import and instantiation

#### 2.3 Enterprise Route Checks
- **Location**: `enterprise/litellm_enterprise/proxy/auth/route_checks.py`
- **Description**: Enterprise-specific route authorization checks
- **Usage**:
  - Used in: `litellm/proxy/auth/route_checks.py`
  - Method: `EnterpriseRouteChecks.should_call_route(route=route)`
- **Integration**: Conditional import with try-except

#### 2.4 Enterprise User API Key Auth
- **Location**: `enterprise/litellm_enterprise/proxy/auth/user_api_key_auth.py`
- **Description**: Enhanced API key authentication for enterprise users
- **Usage**:
  - Used in: `litellm/proxy/auth/user_api_key_auth.py`
  - Function: `enterprise_custom_auth()`
- **Integration**: Conditional import and function call

### 3. Key Management Features

#### 3.1 Enterprise Key Management Parameters
- **Location**: `enterprise/litellm_enterprise/proxy/management_endpoints/key_management_endpoints.py`
- **Description**: Additional key parameters for enterprise users
- **Usage**:
  - Used in: `litellm/proxy/management_endpoints/key_management_endpoints.py` (generate_key_fn)
  - Function: `apply_enterprise_key_management_params(data, team_table)`
  - Parameters include: temporary budget increases, enforced params, etc.
- **Integration**: Conditional import and function call

#### 3.2 Temporary Budget Increases
- **Location**: Key management endpoints
- **Description**: Allows temporary budget increases for API keys
- **Usage**:
  - Parameters: `temp_budget_increase`, `temp_budget_expiry`
  - Requires: `premium_user = True`
  - Documented in: Key management endpoint docstrings
- **Integration**: Applied via `apply_enterprise_key_management_params()`

#### 3.3 Enforced Parameters
- **Location**: `litellm/proxy/proxy_server.py` (lines 2642-2649)
- **Description**: Enforce specific parameters for all requests using a key
- **Usage**:
  - Configuration: `enforced_params` in general settings
  - Requires: `premium_user = True`
  - Error: Raises ValueError if attempted without premium license
- **Integration**: Configuration validation at proxy startup

#### 3.4 Tag-Based Routing & Spend Tracking
- **Location**: Key and team management endpoints
- **Description**: Organize keys/teams with tags for routing and spend tracking
- **Usage**:
  - Parameters: `tags` field in key/team creation
  - Documentation: Links to `/docs/proxy/enterprise#tracking-spend-for-custom-tags`
  - Requires: `premium_user = True`
- **Integration**: Optional parameter in key/team schemas

#### 3.5 Model Access Groups
- **Location**: `litellm/proxy/management_endpoints/key_management_endpoints.py` (lines 2025-2028)
- **Description**: Control which models a key can access via groups
- **Usage**:
  - Feature: Setting model access group on wildcard models
  - Requires: `premium_user = True`
  - Error: Raises HTTPException if attempted without premium license
- **Integration**: Conditional check in key update logic

#### 3.6 Object Permissions
- **Location**: Key management endpoints
- **Description**: Fine-grained permissions for vector stores, agents, and agent access groups
- **Usage**:
  - Parameter: `object_permission` in key schema
  - Format: `{"vector_stores": [...], "agents": [...], "agent_access_groups": [...]}`
  - Requires: `premium_user = True`
- **Integration**: Optional parameter in key schema

### 4. Team Management Features

#### 4.1 Team Admin Assignment
- **Location**: `litellm/proxy/management_endpoints/team_endpoints.py` (lines 2059-2062)
- **Description**: Assign admin users to teams
- **Usage**:
  - Requires: `premium_user = True`
  - Error: Raises HTTPException with premium user message
  - Endpoint: `/team/member/add` with admin role
- **Integration**: Premium user check in endpoint

#### 4.2 Team Tags
- **Location**: Team management endpoints
- **Description**: Tag teams for organization and spend tracking
- **Usage**:
  - Parameter: `tags` field in team creation/update
  - Documentation: Links to enterprise tracking docs
- **Integration**: Optional parameter in team schema

### 5. Callback & Integration Features

#### 5.1 Dynamic Callback Disabling
- **Location**: `enterprise/litellm_enterprise/enterprise_callbacks/callback_controls.py`
- **Description**: Allow disabling specific callbacks via request headers or body
- **Usage**:
  - Header: `x-litellm-disable-callbacks`
  - Body parameter: `litellm_disabled_callbacks`
  - Requires: `premium_user = True` and `litellm.allow_dynamic_callback_disabling = True`
  - Used in: `litellm/litellm_core_utils/litellm_logging.py`
- **Integration**: Conditional check in callback initialization

#### 5.2 PagerDuty Alerting
- **Location**: `enterprise/litellm_enterprise/enterprise_callbacks/pagerduty/pagerduty.py`
- **Description**: Send alerts to PagerDuty for LLM events
- **Usage**:
  - Imported in: `litellm/litellm_core_utils/custom_logger_registry.py`
  - Imported in: `litellm/litellm_core_utils/litellm_logging.py`
  - Callback name: `PagerDutyAlerting`
- **Integration**: Conditional import in callback registry

#### 5.3 Email Notifications
- **Location**: `enterprise/litellm_enterprise/enterprise_callbacks/send_emails/`
- **Description**: Send email notifications for various events
- **Implementations**:
  - **Resend**: `resend_email.py` - Using Resend service
  - **SendGrid**: `sendgrid_email.py` - Using SendGrid service
  - **SMTP**: `smtp_email.py` - Using SMTP protocol
  - **Base**: `base_email.py` - Base class for email loggers
- **Usage**:
  - Imported in: `litellm/litellm_core_utils/litellm_logging.py`
  - Imported in: `litellm/proxy/utils.py`
  - Used in: Key management event hooks, user management event hooks
  - Endpoints: `enterprise/litellm_enterprise/enterprise_callbacks/send_emails/endpoints.py`
- **Integration**: Conditional imports in callback registry and event hooks

#### 5.4 Secret Detection
- **Location**: `enterprise/litellm_enterprise/enterprise_callbacks/secret_detection.py`
- **Description**: Detect and redact secrets in LLM requests/responses
- **Usage**: Enterprise callback for security
- **Integration**: Conditional import in callback registry

#### 5.5 LLM Guard Integration
- **Location**: `enterprise/litellm_enterprise/enterprise_callbacks/llm_guard.py`
- **Description**: Integration with LLM Guard for content moderation
- **Usage**: Enterprise callback for content safety
- **Integration**: Conditional import in callback registry

#### 5.6 Llama Guard Integration
- **Location**: `enterprise/litellm_enterprise/enterprise_callbacks/llama_guard.py`
- **Description**: Integration with Llama Guard for content moderation
- **Usage**: Enterprise callback for content safety
- **Integration**: Conditional import in callback registry

#### 5.7 Custom Guardrail Integration
- **Location**: `enterprise/litellm_enterprise/integrations/custom_guardrail.py`
- **Description**: Enterprise-specific guardrail implementation
- **Usage**:
  - Used in: `litellm/integrations/custom_guardrail.py`
  - Requires: `isinstance(self.event_hook, Mode)` check
- **Integration**: Conditional import in guardrail handler

### 6. Cost Management Features

#### 6.1 Batch Cost Checking
- **Location**: `enterprise/litellm_enterprise/proxy/common_utils/check_batch_cost.py`
- **Description**: Check and enforce costs for batch operations
- **Usage**:
  - Used in: `litellm/proxy/proxy_server.py` (lines 4715-4718)
  - Requires: `llm_router is not None`
  - Class: `CheckBatchCost`
- **Integration**: Conditional import in proxy startup

#### 6.2 Responses Cost Checking
- **Location**: `enterprise/litellm_enterprise/proxy/common_utils/check_responses_cost.py`
- **Description**: Check and enforce costs for responses API
- **Usage**:
  - Used in: `litellm/proxy/proxy_server.py` (lines 4746-4749)
  - Requires: `llm_router is not None`
  - Class: `CheckResponsesCost`
- **Integration**: Conditional import in proxy startup

### 7. Enterprise Hooks

#### 7.1 Managed Files Hook
- **Location**: `enterprise/enterprise_hooks/` (symlink to `litellm_enterprise/proxy/hooks/managed_files.py`)
- **Description**: Hook for managing files in background operations
- **Usage**:
  - Registered in: `enterprise/enterprise_hooks/__init__.py`
  - Hook name: `"managed_files"`
  - Used in: `litellm/proxy/hooks/__init__.py` (ENTERPRISE_PROXY_HOOKS)
- **Integration**: Factory pattern via `get_enterprise_proxy_hook()`

#### 7.2 Blocked User List Hook
- **Location**: `enterprise/enterprise_hooks/blocked_user_list.py`
- **Description**: Hook for blocking specific users
- **Usage**:
  - Used in: `litellm/proxy/management_endpoints/customer_endpoints.py`
  - Class: `_ENTERPRISE_BlockedUserList`
- **Integration**: Conditional import

#### 7.3 Moderation Hooks
- **Location**: `enterprise/enterprise_hooks/`
- **Description**: Content moderation hooks
- **Implementations**:
  - `google_text_moderation.py` - Google Text Moderation API
  - `openai_moderation.py` - OpenAI Moderation API
  - `aporia_ai.py` - Aporia AI integration
  - `banned_keywords.py` - Banned keywords detection
- **Integration**: Registered in ENTERPRISE_PROXY_HOOKS

### 8. Logging & Utilities

#### 8.1 Enterprise Logging Enhancements
- **Location**: `enterprise/litellm_enterprise/litellm_core_utils/litellm_logging.py`
- **Description**: Enhanced logging for enterprise deployments
- **Usage**:
  - Imported in: `litellm/litellm_core_utils/litellm_logging.py`
  - Class: `StandardLoggingPayloadSetup as EnterpriseStandardLoggingPayloadSetup`
- **Integration**: Conditional import with fallback

#### 8.2 Enterprise Type Definitions
- **Location**: `enterprise/litellm_enterprise/types/`
- **Description**: Type definitions for enterprise features
- **Subdirectories**:
  - `enterprise_callbacks/` - Callback-related types
  - `proxy/` - Proxy-related types
- **Integration**: Imported as needed by enterprise modules

## Integration Patterns

### Pattern 1: Conditional Import with Try-Except
```python
try:
    from litellm_enterprise.module import EnterpriseFeature
except ImportError:
    # Feature not available
    pass
```
**Used for**: Most enterprise features to ensure graceful degradation

### Pattern 2: Premium User Check
```python
from litellm.proxy.proxy_server import premium_user

if premium_user is not True:
    raise HTTPException(status_code=403, detail="Enterprise feature")
```
**Used for**: Features that require a valid license

### Pattern 3: Dependency Injection
```python
def __init__(self, premium_user: bool = False):
    self.premium_user = premium_user
```
**Used for**: Passing premium_user flag to components

### Pattern 4: Factory Pattern
```python
def get_enterprise_proxy_hook(hook_name: str):
    if hook_name not in ENTERPRISE_PROXY_HOOKS:
        raise ValueError(f"Unknown hook: {hook_name}")
    return ENTERPRISE_PROXY_HOOKS[hook_name]
```
**Used for**: Dynamic hook instantiation

## License Validation

### License Check Flow
1. Read `LITELLM_LICENSE` environment variable
2. Validate license using `LicenseCheck` class
3. Set global `premium_user` flag
4. Use `premium_user` flag to gate enterprise features

### License Data
- **Type**: `EnterpriseLicenseData` (from `litellm.proxy._types`)
- **Storage**: `premium_user_data` global variable
- **Validation**: Cryptographic validation in `litellm/proxy/auth/litellm_license.py`

## Error Handling

### Common Error Messages
- `"This feature is only available for LiteLLM Enterprise users. {CommonProxyErrors.not_premium_user.value}"`
- `"You must be a LiteLLM Enterprise user to use this feature. If you have a license please set LITELLM_LICENSE in your env."`
- `"Assigning team admins is a premium feature. You must be a LiteLLM Enterprise user..."`

### Graceful Degradation
- Enterprise features fail silently if not available (via try-except)
- Premium user checks raise HTTPException with 403 status
- Configuration validation raises ValueError at startup

## Security Considerations

1. **License Validation**: Cryptographic validation of license keys
2. **API Key Protection**: Enhanced authentication for enterprise users
3. **Audit Logging**: Track all administrative actions
4. **Secret Detection**: Detect and redact secrets in requests/responses
5. **Content Moderation**: Multiple moderation options (Google, OpenAI, Llama Guard, LLM Guard)
6. **Blocked User Lists**: Prevent specific users from accessing the proxy

## Deployment Considerations

1. **Environment Variables**: `LITELLM_LICENSE` required for enterprise features
2. **Database**: Some features require database connectivity (audit logs, SSO)
3. **External Services**: Email, PagerDuty, moderation APIs require credentials
4. **Configuration**: Enterprise features configured via proxy config file or environment variables
