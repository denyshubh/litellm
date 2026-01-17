# Enterprise Features - Quick Reference Guide

## Directory Structure

```
enterprise/
├── LICENSE.md                                    # BerriAI Enterprise License
├── README.md                                     # Enterprise overview
├── enterprise_hooks/                             # Enterprise hooks (5 files)
│   ├── __init__.py
│   ├── aporia_ai.py
│   ├── banned_keywords.py
│   ├── blocked_user_list.py
│   ├── google_text_moderation.py
│   └── openai_moderation.py
├── enterprise_ui/                                # Enterprise UI customizations
├── litellm_enterprise/                           # Main enterprise module
│   ├── enterprise_callbacks/                     # Callbacks (6 modules)
│   │   ├── callback_controls.py                  # Dynamic callback disabling
│   │   ├── llama_guard.py
│   │   ├── llm_guard.py
│   │   ├── secret_detection.py
│   │   ├── pagerduty/                            # PagerDuty alerting
│   │   ├── send_emails/                          # Email system (4 implementations)
│   │   │   ├── base_email.py
│   │   │   ├── resend_email.py
│   │   │   ├── sendgrid_email.py
│   │   │   ├── smtp_email.py
│   │   │   └── endpoints.py
│   │   └── secrets_plugins/
│   ├── integrations/
│   │   └── custom_guardrail.py                   # Enterprise guardrails
│   ├── litellm_core_utils/
│   │   └── litellm_logging.py                    # Enhanced logging
│   ├── proxy/                                    # Proxy features
│   │   ├── auth/                                 # Auth enhancements (3 modules)
│   │   │   ├── custom_sso_handler.py
│   │   │   ├── route_checks.py
│   │   │   └── user_api_key_auth.py
│   │   ├── common_utils/                         # Cost checking (2 modules)
│   │   │   ├── check_batch_cost.py
│   │   │   └── check_responses_cost.py
│   │   ├── hooks/
│   │   │   └── managed_files.py                  # File management
│   │   ├── management_endpoints/                 # Management endpoints
│   │   │   ├── key_management_endpoints.py
│   │   │   └── internal_user_endpoints.py
│   │   ├── vector_stores/                        # Vector store management
│   │   ├── audit_logging_endpoints.py            # Audit logging
│   │   ├── enterprise_routes.py                  # Enterprise routes
│   │   ├── proxy_server.py                       # Enterprise proxy config
│   │   └── utils.py
│   └── types/                                    # Type definitions
│       ├── enterprise_callbacks/
│       └── proxy/
└── cloudformation_stack/                         # AWS CloudFormation
```

## Feature Categories

### 1. Proxy Server (4 features)
- Audit Logging
- SCIM v2 Endpoints
- Custom Branding
- Managed Files

### 2. Authentication (4 features)
- SSO (Microsoft/Google/OIDC)
- Custom SSO Handler
- Enterprise Route Checks
- Enterprise User API Key Auth

### 3. Key Management (6 features)
- Enterprise Key Parameters
- Temporary Budget Increases
- Enforced Parameters
- Tag-Based Routing
- Model Access Groups
- Object Permissions

### 4. Team Management (2 features)
- Team Admin Assignment
- Team Tags

### 5. Callbacks & Integration (7 features)
- Dynamic Callback Disabling
- PagerDuty Alerting
- Email Notifications (Resend, SendGrid, SMTP)
- Secret Detection
- LLM Guard
- Llama Guard
- Custom Guardrails

### 6. Cost Management (2 features)
- Batch Cost Checking
- Responses Cost Checking

### 7. Hooks (3 features)
- Managed Files Hook
- Blocked User List Hook
- Content Moderation Hooks (4 types)

### 8. Utilities (2 features)
- Enterprise Logging Enhancements
- Enterprise Type Definitions

---

## Key Integration Points in Open-Source Code

### Proxy Server (`litellm/proxy/proxy_server.py`)
- Line 538: `premium_user: bool = _license_check.is_premium()`
- Line 573-582: Custom branding (DOCS_TITLE, DOCS_DESCRIPTION)
- Line 2642-2649: Enforced parameters validation
- Line 4715-4718: Batch cost checking
- Line 4746-4749: Responses cost checking

### Management Endpoints
- `team_endpoints.py`: Team admin assignment, team tags, audit logging
- `key_management_endpoints.py`: Enterprise key parameters, model access groups, object permissions
- `internal_user_endpoints.py`: Audit logging
- `ui_sso.py`: SSO implementation, premium user checks
- `scim/scim_v2.py`: SCIM v2 endpoints

### Callbacks & Logging
- `litellm_core_utils/litellm_logging.py`: Enterprise callbacks, dynamic callback disabling
- `litellm_core_utils/custom_logger_registry.py`: PagerDuty, email callbacks
- `proxy/utils.py`: Email callbacks, premium user check

### Authentication
- `auth/litellm_license.py`: License validation
- `auth/user_api_key_auth.py`: Enterprise custom auth
- `auth/route_checks.py`: Enterprise route checks

### Hooks
- `proxy/hooks/__init__.py`: Enterprise hooks registration
- `proxy/hooks/key_management_event_hooks.py`: Email notifications
- `proxy/hooks/user_management_event_hooks.py`: Email notifications

### Response API
- `response_api_endpoints/endpoints.py`: Managed files handling

---

## Premium User Check Locations

| Location | Feature | Error Code |
|----------|---------|-----------|
| `team_endpoints.py:2059` | Team admin assignment | 400 |
| `key_management_endpoints.py:2025` | Model access groups on wildcard | 403 |
| `ui_sso.py:219` | SSO for >5 users | 403 |
| `ui_sso.py:2694` | SSO setup | 403 |
| `proxy_server.py:2595` | Allowed IPs | ValueError |
| `proxy_server.py:2642` | Enforced params | ValueError |
| `scim/scim_v2.py:122` | SCIM v2 endpoints | 403 |
| `pass_through_endpoints.py:2117` | Pass-through auth | ValueError |
| `management_endpoints/common_utils.py:52` | Premium metadata fields | 403 |

---

## Environment Variables for Enterprise Features

| Variable | Purpose | Example |
|----------|---------|---------|
| `LITELLM_LICENSE` | License key | `license_key_here` |
| `DOCS_TITLE` | Custom API title | `My Company API` |
| `DOCS_DESCRIPTION` | Custom API description | `Enterprise LLM Gateway` |
| `MICROSOFT_CLIENT_ID` | Microsoft SSO | `client_id_here` |
| `GOOGLE_CLIENT_ID` | Google SSO | `client_id_here` |
| `GENERIC_CLIENT_ID` | Generic OIDC SSO | `client_id_here` |

---

## Configuration for Enterprise Features

### Audit Logging
```python
litellm.store_audit_logs = True
```

### Dynamic Callback Disabling
```python
litellm.allow_dynamic_callback_disabling = True
```

### Enforced Parameters
```yaml
general_settings:
  enforced_params:
    - "temperature"
    - "max_tokens"
```

### Allowed IPs
```yaml
general_settings:
  allowed_ips:
    - "192.168.1.0/24"
    - "10.0.0.0/8"
```

---

## Common Error Messages

### Not Premium User
```
This feature is only available for LiteLLM Enterprise users. 
If you have a license please set `LITELLM_LICENSE` in your env. 
Get a 7 day trial key here: https://www.litellm.ai/#trial
```

### Team Admin Assignment
```
Assigning team admins is a premium feature. You must be a LiteLLM Enterprise user 
to use this feature. If you have a license please set `LITELLM_LICENSE` in your env.
```

### SSO Limit Exceeded
```
You must be a LiteLLM Enterprise user to use SSO for more than 5 users. 
If you have a license please set `LITELLM_LICENSE` in your env.
```

---

## How to Enable Enterprise Features

### 1. Obtain License
- Trial: https://www.litellm.ai/#trial (7 days)
- Contact: https://calendly.com/d/4mp-gd3-k5k/litellm-1-1-onboarding-chat

### 2. Set License Environment Variable
```bash
export LITELLM_LICENSE="your_license_key_here"
```

### 3. Restart Proxy Server
```bash
python -m litellm.proxy.proxy_server
```

### 4. Verify Premium Status
```python
from litellm.proxy.proxy_server import premium_user
print(f"Premium user: {premium_user}")
```

---

## Graceful Degradation

All enterprise features use try-except blocks for graceful degradation:

```python
try:
    from litellm_enterprise.module import EnterpriseFeature
    # Use enterprise feature
except ImportError:
    # Feature not available, continue without it
    pass
```

This means:
- Open-source deployments work without enterprise code
- Enterprise features are optional
- No hard dependencies on enterprise modules
- Proxy server starts even if enterprise code is missing

---

## Testing Enterprise Features

### Check if Premium
```python
from litellm.proxy.proxy_server import premium_user
assert premium_user is True
```

### Check License Data
```python
from litellm.proxy.proxy_server import premium_user_data
print(premium_user_data)
```

### Test Feature Access
```python
# Try to access enterprise feature
# Should work if premium_user is True
# Should raise HTTPException(403) if premium_user is False
```

---

## Troubleshooting

### License Not Recognized
1. Check `LITELLM_LICENSE` environment variable is set
2. Verify license key is valid
3. Check license hasn't expired
4. Restart proxy server after setting license

### Feature Still Restricted
1. Verify `premium_user` flag is True
2. Check license validation in logs
3. Ensure proxy server restarted after license change

### Enterprise Module Import Error
1. Check enterprise code is available
2. Verify Python path includes enterprise directory
3. Check for circular imports
4. Review error logs for details

---

## Related Resources

- **Enterprise Docs**: https://docs.litellm.ai/docs/proxy/enterprise
- **Pricing**: https://www.litellm.ai/#pricing
- **Trial**: https://www.litellm.ai/#trial
- **Contact**: https://calendly.com/d/4mp-gd3-k5k/litellm-1-1-onboarding-chat
- **License File**: `enterprise/LICENSE.md`
- **Enterprise README**: `enterprise/README.md`

---

## Summary

- **30 Enterprise Features** across 8 categories
- **50+ Integration Points** in open-source code
- **Graceful Degradation** ensures compatibility
- **Premium User Flag** gates all enterprise features
- **License Validation** via cryptographic keys
- **Conditional Imports** prevent hard dependencies
