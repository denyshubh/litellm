# LiteLLM Enterprise Features - Complete Mapping

**Last Updated**: January 16, 2026  
**License**: BerriAI Enterprise License (see `enterprise/LICENSE.md`)

## Quick Reference

| Feature | Category | Location | Premium Required | Status |
|---------|----------|----------|------------------|--------|
| Audit Logging | Proxy | `enterprise/litellm_enterprise/proxy/audit_logging_endpoints.py` | Yes | Active |
| SCIM v2 | Proxy | `litellm/proxy/management_endpoints/scim/scim_v2.py` | Yes | Active |
| SSO (Microsoft/Google/OIDC) | Auth | `litellm/proxy/management_endpoints/ui_sso.py` | Yes (5 user free tier) | Active |
| Custom Branding | Proxy | `litellm/proxy/proxy_server.py` | Yes | Active |
| Managed Files | Hooks | `enterprise/litellm_enterprise/proxy/hooks/managed_files.py` | Yes | Active |
| PagerDuty Alerting | Callbacks | `enterprise/litellm_enterprise/enterprise_callbacks/pagerduty/` | Yes | Active |
| Email Notifications | Callbacks | `enterprise/litellm_enterprise/enterprise_callbacks/send_emails/` | Yes | Active |
| Secret Detection | Callbacks | `enterprise/litellm_enterprise/enterprise_callbacks/secret_detection.py` | Yes | Active |
| LLM Guard | Callbacks | `enterprise/litellm_enterprise/enterprise_callbacks/llm_guard.py` | Yes | Active |
| Llama Guard | Callbacks | `enterprise/litellm_enterprise/enterprise_callbacks/llama_guard.py` | Yes | Active |
| Custom Guardrails | Integration | `enterprise/litellm_enterprise/integrations/custom_guardrail.py` | Yes | Active |
| Dynamic Callback Disabling | Callbacks | `enterprise/litellm_enterprise/enterprise_callbacks/callback_controls.py` | Yes | Active |
| Temporary Budget Increases | Key Mgmt | `enterprise/litellm_enterprise/proxy/management_endpoints/` | Yes | Active |
| Enforced Parameters | Key Mgmt | `litellm/proxy/proxy_server.py` | Yes | Active |
| Tag-Based Routing | Key/Team Mgmt | Key/Team endpoints | Yes | Active |
| Model Access Groups | Key Mgmt | `litellm/proxy/management_endpoints/key_management_endpoints.py` | Yes | Active |
| Object Permissions | Key Mgmt | Key management endpoints | Yes | Active |
| Team Admin Assignment | Team Mgmt | `litellm/proxy/management_endpoints/team_endpoints.py` | Yes | Active |
| Batch Cost Checking | Cost Mgmt | `enterprise/litellm_enterprise/proxy/common_utils/check_batch_cost.py` | Yes | Active |
| Responses Cost Checking | Cost Mgmt | `enterprise/litellm_enterprise/proxy/common_utils/check_responses_cost.py` | Yes | Active |
| Blocked User List | Hooks | `enterprise/enterprise_hooks/blocked_user_list.py` | Yes | Active |
| Content Moderation Hooks | Hooks | `enterprise/enterprise_hooks/` | Yes | Active |

---

## Detailed Feature Documentation

### PROXY SERVER FEATURES

#### 1. Audit Logging
**Purpose**: Track all administrative actions on the proxy server  
**Location**: `enterprise/litellm_enterprise/proxy/audit_logging_endpoints.py`  
**Enabled By**: `litellm.store_audit_logs = True`  
**Premium Required**: Yes  
**Used In**:
- `litellm/proxy/management_endpoints/team_endpoints.py` - Team creation/updates
- `litellm/proxy/management_endpoints/internal_user_endpoints.py` - User management
- `litellm/proxy/management_endpoints/mcp_management_endpoints.py` - MCP server changes

**Integration Pattern**:
```python
if litellm.store_audit_logs is True:
    _create_team_update_audit_log(...)
```

**Events Logged**:
- Team creation/updates
- User creation/updates
- Key creation/updates
- Administrative actions

---

#### 2. SCIM v2 Endpoints
**Purpose**: System for Cross-domain Identity Management v2 for enterprise user/team provisioning  
**Location**: `litellm/proxy/management_endpoints/scim/scim_v2.py`  
**Premium Required**: Yes  
**Endpoints**: `/scim/v2/*`  
**Dependencies**: `_premium_user_check` decorator  

**Integration Pattern**:
```python
scim_router = APIRouter(
    prefix="/scim/v2",
    tags=["✨ SCIM v2 (Enterprise Only)"],
    dependencies=[Depends(_premium_user_check)],
)
```

**Features**:
- User provisioning/deprovisioning
- Team management
- Group management
- Standard SCIM v2 compliance

---

#### 3. Custom Branding
**Purpose**: Customize API documentation appearance  
**Location**: `litellm/proxy/proxy_server.py` (lines 573-582)  
**Premium Required**: Yes  
**Environment Variables**:
- `DOCS_TITLE` - Custom API title
- `DOCS_DESCRIPTION` - Custom API description

**Integration Pattern**:
```python
_title = os.getenv("DOCS_TITLE", "LiteLLM API") if premium_user else "LiteLLM API"
_description = (
    os.getenv("DOCS_DESCRIPTION", ...) if premium_user else default_description
)
```

**Affects**: OpenAPI documentation display

---

#### 4. Managed Files
**Purpose**: Handle file management for background/queued responses  
**Location**: `enterprise/litellm_enterprise/proxy/hooks/managed_files.py`  
**Premium Required**: Yes  
**Used In**: `litellm/proxy/response_api_endpoints/endpoints.py`  
**Triggered For**: `background=true` and status in ["queued", "in_progress"]

**Integration Pattern**:
```python
if data.get("background") and isinstance(response, ResponsesAPIResponse):
    if response.status in ["queued", "in_progress"]:
        from litellm_enterprise.proxy.hooks.managed_files import (
            _PROXY_LiteLLMManagedFiles,
        )
```

---

### AUTHENTICATION & AUTHORIZATION FEATURES

#### 5. SSO (Single Sign-On)
**Purpose**: Enterprise SSO with multiple identity providers  
**Location**: `litellm/proxy/management_endpoints/ui_sso.py`  
**Premium Required**: Yes (Free tier: 5 users max)  
**Supported Providers**:
- Microsoft Azure AD
- Google OAuth
- Generic OIDC

**Environment Variables**:
- `MICROSOFT_CLIENT_ID` - Microsoft Azure AD client ID
- `GOOGLE_CLIENT_ID` - Google OAuth client ID
- `GENERIC_CLIENT_ID` - Generic OIDC client ID

**Free Tier Limitation**:
```python
if premium_user is not True:
    # Check if under 'free SSO user' limit (5 users)
    if user_count > 5:
        raise HTTPException(status_code=403, detail="Premium feature required")
```

**Premium Tier**: Unlimited users

---

#### 6. Custom SSO Handler
**Purpose**: Enterprise-specific SSO handler implementation  
**Location**: `enterprise/litellm_enterprise/proxy/auth/custom_sso_handler.py`  
**Premium Required**: Yes  
**Used In**: `litellm/proxy/management_endpoints/ui_sso.py`  
**Configuration**: `user_custom_ui_sso_sign_in_handler`

---

#### 7. Enterprise Route Checks
**Purpose**: Enterprise-specific route authorization  
**Location**: `enterprise/litellm_enterprise/proxy/auth/route_checks.py`  
**Premium Required**: Yes  
**Used In**: `litellm/proxy/auth/route_checks.py`

**Integration Pattern**:
```python
try:
    from litellm_enterprise.proxy.auth.route_checks import EnterpriseRouteChecks
    EnterpriseRouteChecks.should_call_route(route=route)
except ImportError:
    pass
```

---

#### 8. Enterprise User API Key Auth
**Purpose**: Enhanced API key authentication for enterprise users  
**Location**: `enterprise/litellm_enterprise/proxy/auth/user_api_key_auth.py`  
**Premium Required**: Yes  
**Used In**: `litellm/proxy/auth/user_api_key_auth.py`  
**Function**: `enterprise_custom_auth()`

---

### KEY MANAGEMENT FEATURES

#### 9. Enterprise Key Management Parameters
**Purpose**: Additional key parameters for enterprise users  
**Location**: `enterprise/litellm_enterprise/proxy/management_endpoints/key_management_endpoints.py`  
**Premium Required**: Yes  
**Used In**: `litellm/proxy/management_endpoints/key_management_endpoints.py` (generate_key_fn)  
**Function**: `apply_enterprise_key_management_params(data, team_table)`

**Additional Parameters**:
- Temporary budget increases
- Enforced parameters
- Advanced routing options

---

#### 10. Temporary Budget Increases
**Purpose**: Temporarily increase budget for a key  
**Location**: Key management endpoints  
**Premium Required**: Yes  
**Parameters**:
- `temp_budget_increase` - Amount to increase budget
- `temp_budget_expiry` - When the increase expires

**Example**:
```json
{
  "temp_budget_increase": 100.0,
  "temp_budget_expiry": "2024-02-01T00:00:00Z"
}
```

---

#### 11. Enforced Parameters
**Purpose**: Enforce specific parameters for all requests using a key  
**Location**: `litellm/proxy/proxy_server.py` (lines 2642-2649)  
**Premium Required**: Yes  
**Configuration**: `enforced_params` in general settings

**Validation**:
```python
if (general_settings.get("enforced_params") is not None
    and premium_user is not True):
    raise ValueError("Trying to use `enforced_params` requires premium license")
```

**Use Cases**:
- Enforce specific model parameters
- Enforce safety settings
- Enforce logging requirements

---

#### 12. Tag-Based Routing & Spend Tracking
**Purpose**: Organize keys/teams with tags for routing and spend tracking  
**Location**: Key and team management endpoints  
**Premium Required**: Yes  
**Parameter**: `tags` field in key/team creation

**Documentation**: https://litellm.vercel.app/docs/proxy/enterprise#tracking-spend-for-custom-tags

**Example**:
```json
{
  "tags": ["production", "high-priority", "customer-a"]
}
```

---

#### 13. Model Access Groups
**Purpose**: Control which models a key can access via groups  
**Location**: `litellm/proxy/management_endpoints/key_management_endpoints.py` (lines 2025-2028)  
**Premium Required**: Yes  
**Feature**: Setting model access group on wildcard models

**Validation**:
```python
if setting_model_access_group_on_wildcard:
    if premium_user is not True:
        raise HTTPException(
            status_code=403,
            detail="Setting a model access group on a wildcard model is only available for LiteLLM Enterprise users"
        )
```

---

#### 14. Object Permissions
**Purpose**: Fine-grained permissions for vector stores, agents, and agent access groups  
**Location**: Key management endpoints  
**Premium Required**: Yes  
**Parameter**: `object_permission` in key schema

**Format**:
```json
{
  "object_permission": {
    "vector_stores": ["vector_store_1", "vector_store_2"],
    "agents": ["agent_1", "agent_2"],
    "agent_access_groups": ["dev_group", "prod_group"]
  }
}
```

---

### TEAM MANAGEMENT FEATURES

#### 15. Team Admin Assignment
**Purpose**: Assign admin users to teams  
**Location**: `litellm/proxy/management_endpoints/team_endpoints.py` (lines 2059-2062)  
**Premium Required**: Yes  
**Endpoint**: `/team/member/add` with admin role

**Validation**:
```python
if data.role == "admin":
    if premium_user is not True:
        raise HTTPException(
            status_code=400,
            detail="Assigning team admins is a premium feature"
        )
```

---

#### 16. Team Tags
**Purpose**: Tag teams for organization and spend tracking  
**Location**: Team management endpoints  
**Premium Required**: Yes  
**Parameter**: `tags` field in team creation/update

**Documentation**: https://litellm.vercel.app/docs/proxy/enterprise#tracking-spend-for-custom-tags

---

### CALLBACK & INTEGRATION FEATURES

#### 17. Dynamic Callback Disabling
**Purpose**: Allow disabling specific callbacks via request headers or body  
**Location**: `enterprise/litellm_enterprise/enterprise_callbacks/callback_controls.py`  
**Premium Required**: Yes  
**Configuration**: `litellm.allow_dynamic_callback_disabling = True`

**Methods**:
1. **Header**: `x-litellm-disable-callbacks: callback1,callback2`
2. **Body Parameter**: `litellm_disabled_callbacks: ["callback1", "callback2"]`

**Used In**: `litellm/litellm_core_utils/litellm_logging.py`

**Integration Pattern**:
```python
disabled_callbacks = EnterpriseCallbackControls.get_disabled_callbacks(
    litellm_params, standard_callback_dynamic_params
)
if EnterpriseCallbackControls.is_callback_disabled_dynamically(
    callback, litellm_params, standard_callback_dynamic_params
):
    # Skip this callback
    continue
```

---

#### 18. PagerDuty Alerting
**Purpose**: Send alerts to PagerDuty for LLM events  
**Location**: `enterprise/litellm_enterprise/enterprise_callbacks/pagerduty/pagerduty.py`  
**Premium Required**: Yes  
**Callback Name**: `PagerDutyAlerting`

**Imported In**:
- `litellm/litellm_core_utils/custom_logger_registry.py`
- `litellm/litellm_core_utils/litellm_logging.py`

**Configuration**: PagerDuty API key and integration settings

---

#### 19. Email Notifications
**Purpose**: Send email notifications for various events  
**Location**: `enterprise/litellm_enterprise/enterprise_callbacks/send_emails/`  
**Premium Required**: Yes

**Implementations**:
1. **Resend** (`resend_email.py`) - Using Resend service
2. **SendGrid** (`sendgrid_email.py`) - Using SendGrid service
3. **SMTP** (`smtp_email.py`) - Using SMTP protocol
4. **Base** (`base_email.py`) - Base class for email loggers

**Imported In**:
- `litellm/litellm_core_utils/litellm_logging.py`
- `litellm/proxy/utils.py`
- `litellm/proxy/hooks/key_management_event_hooks.py`
- `litellm/proxy/hooks/user_management_event_hooks.py`

**Email Events**:
- Key created
- Key rotated
- User created
- User updated

**Endpoints**: `enterprise/litellm_enterprise/enterprise_callbacks/send_emails/endpoints.py`

---

#### 20. Secret Detection
**Purpose**: Detect and redact secrets in LLM requests/responses  
**Location**: `enterprise/litellm_enterprise/enterprise_callbacks/secret_detection.py`  
**Premium Required**: Yes  
**Callback Name**: `SecretDetection`

**Imported In**: `litellm/litellm_core_utils/litellm_logging.py`

---

#### 21. LLM Guard Integration
**Purpose**: Integration with LLM Guard for content moderation  
**Location**: `enterprise/litellm_enterprise/enterprise_callbacks/llm_guard.py`  
**Premium Required**: Yes  
**Callback Name**: `LLMGuard`

**Imported In**: `litellm/litellm_core_utils/litellm_logging.py`

---

#### 22. Llama Guard Integration
**Purpose**: Integration with Llama Guard for content moderation  
**Location**: `enterprise/litellm_enterprise/enterprise_callbacks/llama_guard.py`  
**Premium Required**: Yes  
**Callback Name**: `LlamaGuard`

**Imported In**: `litellm/litellm_core_utils/litellm_logging.py`

---

#### 23. Custom Guardrail Integration
**Purpose**: Enterprise-specific guardrail implementation  
**Location**: `enterprise/litellm_enterprise/integrations/custom_guardrail.py`  
**Premium Required**: Yes  
**Used In**: `litellm/integrations/custom_guardrail.py`

**Integration Pattern**:
```python
if isinstance(self.event_hook, Mode):
    try:
        from litellm_enterprise.integrations.custom_guardrail import (
            EnterpriseCustomGuardrailHelper,
        )
    except ImportError:
        pass
```

---

### COST MANAGEMENT FEATURES

#### 24. Batch Cost Checking
**Purpose**: Check and enforce costs for batch operations  
**Location**: `enterprise/litellm_enterprise/proxy/common_utils/check_batch_cost.py`  
**Premium Required**: Yes  
**Used In**: `litellm/proxy/proxy_server.py` (lines 4715-4718)  
**Class**: `CheckBatchCost`

**Integration Pattern**:
```python
if llm_router is not None:
    try:
        from litellm_enterprise.proxy.common_utils.check_batch_cost import (
            CheckBatchCost,
        )
    except ImportError:
        pass
```

---

#### 25. Responses Cost Checking
**Purpose**: Check and enforce costs for responses API  
**Location**: `enterprise/litellm_enterprise/proxy/common_utils/check_responses_cost.py`  
**Premium Required**: Yes  
**Used In**: `litellm/proxy/proxy_server.py` (lines 4746-4749)  
**Class**: `CheckResponsesCost`

---

### ENTERPRISE HOOKS

#### 26. Managed Files Hook
**Purpose**: Hook for managing files in background operations  
**Location**: `enterprise/enterprise_hooks/` (symlink to `litellm_enterprise/proxy/hooks/managed_files.py`)  
**Premium Required**: Yes  
**Hook Name**: `"managed_files"`

**Registration**:
```python
ENTERPRISE_PROXY_HOOKS: Dict[str, Type[CustomLogger]] = {
    "managed_files": _PROXY_LiteLLMManagedFiles,
}
```

**Used In**: `litellm/proxy/hooks/__init__.py` (ENTERPRISE_PROXY_HOOKS)

---

#### 27. Blocked User List Hook
**Purpose**: Hook for blocking specific users  
**Location**: `enterprise/enterprise_hooks/blocked_user_list.py`  
**Premium Required**: Yes  
**Class**: `_ENTERPRISE_BlockedUserList`

**Used In**: `litellm/proxy/management_endpoints/customer_endpoints.py`

**Integration Pattern**:
```python
try:
    from enterprise.enterprise_hooks.blocked_user_list import (
        _ENTERPRISE_BlockedUserList,
    )
except ImportError:
    pass
```

---

#### 28. Content Moderation Hooks
**Purpose**: Content moderation hooks  
**Location**: `enterprise/enterprise_hooks/`  
**Premium Required**: Yes

**Implementations**:
1. **Google Text Moderation** (`google_text_moderation.py`)
   - Uses Google Text Moderation API
   - Detects harmful content

2. **OpenAI Moderation** (`openai_moderation.py`)
   - Uses OpenAI Moderation API
   - Detects harmful content

3. **Aporia AI** (`aporia_ai.py`)
   - Integration with Aporia AI platform
   - Model monitoring and drift detection

4. **Banned Keywords** (`banned_keywords.py`)
   - Detects banned keywords in requests/responses
   - Customizable keyword lists

**Registration**: All registered in `ENTERPRISE_PROXY_HOOKS`

---

### LOGGING & UTILITIES

#### 29. Enterprise Logging Enhancements
**Purpose**: Enhanced logging for enterprise deployments  
**Location**: `enterprise/litellm_enterprise/litellm_core_utils/litellm_logging.py`  
**Premium Required**: Yes  
**Used In**: `litellm/litellm_core_utils/litellm_logging.py`  
**Class**: `StandardLoggingPayloadSetup as EnterpriseStandardLoggingPayloadSetup`

**Integration Pattern**:
```python
try:
    from litellm_enterprise.litellm_core_utils.litellm_logging import (
        StandardLoggingPayloadSetup as EnterpriseStandardLoggingPayloadSetup,
    )
except ImportError:
    pass
```

---

#### 30. Enterprise Type Definitions
**Purpose**: Type definitions for enterprise features  
**Location**: `enterprise/litellm_enterprise/types/`  
**Premium Required**: Yes

**Subdirectories**:
- `enterprise_callbacks/` - Callback-related types
  - `send_emails/` - Email event types
- `proxy/` - Proxy-related types
  - `audit_logging_endpoints.py` - Audit log types
  - `proxy_server.py` - Proxy configuration types

---

## Integration Patterns Summary

### Pattern 1: Conditional Import with Try-Except
Used for most enterprise features to ensure graceful degradation:
```python
try:
    from litellm_enterprise.module import EnterpriseFeature
except ImportError:
    # Feature not available
    pass
```

### Pattern 2: Premium User Check
Used for features that require a valid license:
```python
from litellm.proxy.proxy_server import premium_user

if premium_user is not True:
    raise HTTPException(status_code=403, detail="Enterprise feature")
```

### Pattern 3: Dependency Injection
Used for passing premium_user flag to components:
```python
def __init__(self, premium_user: bool = False):
    self.premium_user = premium_user
```

### Pattern 4: Factory Pattern
Used for dynamic hook instantiation:
```python
def get_enterprise_proxy_hook(hook_name: str):
    if hook_name not in ENTERPRISE_PROXY_HOOKS:
        raise ValueError(f"Unknown hook: {hook_name}")
    return ENTERPRISE_PROXY_HOOKS[hook_name]
```

---

## License Validation

### License Check Flow
1. Read `LITELLM_LICENSE` environment variable
2. Validate license using `LicenseCheck` class in `litellm/proxy/auth/litellm_license.py`
3. Set global `premium_user` flag
4. Use `premium_user` flag to gate enterprise features

### License Data
- **Type**: `EnterpriseLicenseData` (from `litellm.proxy._types`)
- **Storage**: `premium_user_data` global variable in `litellm/proxy/proxy_server.py`
- **Validation**: Cryptographic validation using RSA keys

### Getting a License
- Trial: https://www.litellm.ai/#trial
- Pricing: https://www.litellm.ai/#pricing
- Contact: https://calendly.com/d/4mp-gd3-k5k/litellm-1-1-onboarding-chat

---

## Error Messages

### Common Error Messages for Non-Premium Users

1. **Generic Enterprise Feature**:
   ```
   This feature is only available for LiteLLM Enterprise users. 
   If you have a license please set `LITELLM_LICENSE` in your env. 
   Get a 7 day trial key here: https://www.litellm.ai/#trial
   ```

2. **Team Admin Assignment**:
   ```
   Assigning team admins is a premium feature. You must be a LiteLLM Enterprise user 
   to use this feature. If you have a license please set `LITELLM_LICENSE` in your env.
   ```

3. **SSO**:
   ```
   You must be a LiteLLM Enterprise user to use SSO for more than 5 users. 
   If you have a license please set `LITELLM_LICENSE` in your env.
   ```

4. **Model Access Groups**:
   ```
   Setting a model access group on a wildcard model is only available for 
   LiteLLM Enterprise users.
   ```

5. **Enforced Parameters**:
   ```
   Trying to use `enforced_params` requires a LiteLLM Enterprise license.
   ```

---

## Security Considerations

1. **License Validation**: Cryptographic validation of license keys
2. **API Key Protection**: Enhanced authentication for enterprise users
3. **Audit Logging**: Track all administrative actions
4. **Secret Detection**: Detect and redact secrets in requests/responses
5. **Content Moderation**: Multiple moderation options (Google, OpenAI, Llama Guard, LLM Guard)
6. **Blocked User Lists**: Prevent specific users from accessing the proxy
7. **SSO Integration**: Secure authentication with identity providers
8. **Custom Guardrails**: Enterprise-specific content filtering

---

## Deployment Considerations

1. **Environment Variables**:
   - `LITELLM_LICENSE` - Required for enterprise features
   - `DOCS_TITLE` - Custom API title (premium only)
   - `DOCS_DESCRIPTION` - Custom API description (premium only)
   - `MICROSOFT_CLIENT_ID` - Microsoft SSO (premium only)
   - `GOOGLE_CLIENT_ID` - Google SSO (premium only)
   - `GENERIC_CLIENT_ID` - Generic OIDC SSO (premium only)

2. **Database**: Some features require database connectivity
   - Audit logs
   - SSO user management
   - Key/team management

3. **External Services**: Email, PagerDuty, moderation APIs require credentials
   - Resend API key
   - SendGrid API key
   - SMTP credentials
   - PagerDuty API key
   - Google Moderation API key
   - OpenAI Moderation API key

4. **Configuration**: Enterprise features configured via:
   - Proxy config file (YAML)
   - Environment variables
   - API endpoints

---

## Related Documentation

- **Enterprise License**: `enterprise/LICENSE.md`
- **Enterprise README**: `enterprise/README.md`
- **License Checking**: `litellm/proxy/auth/litellm_license.py`
- **Proxy Server**: `litellm/proxy/proxy_server.py`
- **Premium User Check**: `litellm/proxy/utils.py` (_premium_user_check function)
- **Enterprise Docs**: https://docs.litellm.ai/docs/proxy/enterprise

---

## Summary Statistics

- **Total Enterprise Features**: 30
- **Enterprise Directories**: 5 (enterprise_hooks, enterprise_ui, litellm_enterprise, cloudformation_stack, dist)
- **Enterprise Modules**: 15+
- **Integration Points in Open-Source**: 50+
- **Premium User Checks**: 20+
- **Conditional Imports**: 30+

---

*This document provides a comprehensive mapping of all enterprise features in the LiteLLM repository. For the latest information, refer to the official documentation at https://docs.litellm.ai/docs/proxy/enterprise*
