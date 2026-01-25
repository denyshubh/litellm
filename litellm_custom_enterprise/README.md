# LiteLLM Custom Enterprise Module

A custom enterprise module that extends the open-source LiteLLM proxy with multi-tenant enterprise features.

## Premium Features

The following features require `premium_user` to be `True` in the LiteLLM proxy configuration:

| Feature | Description | Graceful Degradation |
|---------|-------------|---------------------|
| **Dynamic Callback Controls** | Disable specific callbacks per-request via `x-litellm-disable-callbacks` header or `litellm_disabled_callbacks` in request body | Callbacks run normally when premium_user is False |
| **Secret Detection Guardrail** | Automatically detect and redact secrets (API keys, tokens, credentials) from LLM inputs | Requests pass through without secret detection when premium_user is False |
| **Content Moderation Guardrails** | Llama Guard and LLM Guard integration for content filtering | Requests pass through without content moderation when premium_user is False |

When `premium_user` is `False`, these features gracefully degrade:
- A warning is logged indicating the feature is premium-only
- The request continues without the premium feature
- Core LiteLLM functionality remains unaffected

To enable premium features, ensure your LiteLLM proxy is configured with a valid enterprise license.

## Features

- **Multi-Tenant Organization Management**: Create and manage organizations as top-level tenants with isolated environments
- **Team Management**: Organize users and resources by department or project within organizations
- **Microsoft Entra ID SSO**: Single sign-on integration with Azure AD/Entra ID
- **AD Group Mapping**: Automatic role and team assignment based on Azure AD groups
- **Cost Tracking**: Comprehensive usage cost tracking at organization, team, user, and API key levels
- **Budget Management**: Soft and hard budget limits with configurable periods
- **Rate Limiting**: Distributed rate limiting using Redis with RPM/TPM controls
- **Audit Logging**: Complete audit trail for security and compliance
- **Secret Management**: Integration with AWS Secrets Manager and HashiCorp Vault
- **Dashboard Analytics**: Enhanced metrics and reporting APIs

## API Endpoints

All custom enterprise endpoints are prefixed with `/custom` to distinguish them from standard LiteLLM and BerriAI enterprise endpoints:

| Module | Endpoint Prefix | Description |
|--------|-----------------|-------------|
| Multi-Tenant | `/custom/organization/*`, `/custom/team/*`, `/custom/membership/*` | Organization and team management |
| Auth/SSO | `/custom/sso/*`, `/custom/ad-mappings/*` | SSO login and AD group mappings |
| Billing | `/custom/costs/*`, `/custom/budgets/*`, `/custom/reports/*` | Cost tracking and budget management |
| Rate Limiting | `/custom/rate-limits/*` | Rate limit configuration and status |
| Audit | `/custom/audit-logs/*` | Audit log queries |
| Secrets | `/custom/secrets/*` | Secret management |
| Dashboard | `/custom/dashboard/*` | Metrics and analytics |

## Installation

```bash
# Install with all optional dependencies
pip install litellm-custom-enterprise[all]

# Install with specific integrations
pip install litellm-custom-enterprise[aws]      # AWS Secrets Manager
pip install litellm-custom-enterprise[azure]    # Azure/Entra ID
```

## Quick Start

### Integration with LiteLLM Proxy

```python
from fastapi import FastAPI
from litellm_custom_enterprise import (
    CustomEnterpriseConfig,
    setup_custom_enterprise,
)

# Your LiteLLM proxy app
app = FastAPI()

# Configure the custom enterprise module
config = CustomEnterpriseConfig(
    enabled=True,
    enable_multi_tenant=True,
    enable_billing=True,
    enable_rate_limiting=True,
    enable_audit=True,
    # Optional: Enable SSO
    enable_sso=False,
    entra_tenant_id="your-tenant-id",
    entra_client_id="your-client-id",
    # Optional: Enable secrets management
    enable_secrets=False,
    secret_manager_type="aws",  # or "vault"
)

# Set up during app startup
@app.on_event("startup")
async def startup():
    # Get your prisma client and redis client
    prisma_client = ...  # Your Prisma client
    redis_client = ...   # Your Redis client (optional, for rate limiting)
    
    # Initialize the custom enterprise module
    await setup_custom_enterprise(
        app=app,
        prisma_client=prisma_client,
        config=config,
        redis_client=redis_client,
    )
```

### Manual Router Registration

If you need more control over router registration:

```python
from litellm_custom_enterprise import get_custom_enterprise_routers

# Get all routers
routers = get_custom_enterprise_routers()

# Register specific routers
app.include_router(routers["multi_tenant"])
app.include_router(routers["billing"])
app.include_router(routers["audit"])
```

## Module Structure

```
litellm_custom_enterprise/
├── __init__.py           # Main module entry point
├── _version.py           # Version information
├── integration.py        # LiteLLM proxy integration
├── multi_tenant/         # Organization and team management
├── auth/                 # SSO and RBAC
├── billing/              # Cost tracking and budgets
├── secrets/              # Secret management integrations
├── rate_limiting/        # Distributed rate limiting
├── audit/                # Audit logging
├── dashboard/            # Metrics and analytics APIs
├── types/                # Type definitions
├── db/                   # Database schema extensions
└── common/               # Shared utilities
```

## Requirements

- Python 3.9+
- LiteLLM Proxy
- PostgreSQL (for data persistence)
- Redis (for rate limiting)

## Configuration

The module can be configured via:
- `CustomEnterpriseConfig` class
- Environment variables
- YAML configuration file

### Configuration Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `enabled` | bool | True | Enable/disable the entire module |
| `enable_multi_tenant` | bool | True | Enable multi-tenant features |
| `enable_sso` | bool | False | Enable Entra ID SSO |
| `enable_billing` | bool | True | Enable cost tracking and budgets |
| `enable_rate_limiting` | bool | True | Enable rate limiting |
| `enable_audit` | bool | True | Enable audit logging |
| `enable_secrets` | bool | False | Enable secret management |
| `entra_tenant_id` | str | None | Azure AD tenant ID |
| `entra_client_id` | str | None | Azure AD client ID |
| `secret_manager_type` | str | None | "aws" or "vault" |

## Integration with LiteLLM Proxy

This module integrates with the LiteLLM proxy through:
- FastAPI router registration (all endpoints under `/custom` prefix)
- Middleware injection for tenant isolation
- Custom callbacks for usage tracking
- Database schema extensions

## License

Proprietary - See LICENSE file for details.
