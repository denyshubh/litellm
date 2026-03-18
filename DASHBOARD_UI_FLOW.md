# LiteLLM Dashboard UI - Architecture & Flow Analysis

This document explains how the LiteLLM Dashboard UI (`ui/litellm-dashboard`) communicates with the LiteLLM Proxy/Gateway, enabling you to run them separately.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                              USER'S BROWSER                                      │
│  ┌─────────────────────────────────────────────────────────────────────────────┐│
│  │                    LiteLLM Dashboard (Next.js 14 App)                       ││
│  │  ┌─────────────────┐    ┌──────────────────┐    ┌────────────────────────┐ ││
│  │  │  React Query    │    │   networking.tsx │    │  Cookie-based Auth     │ ││
│  │  │  (Data Cache)   │◄──►│  (API Client)    │◄──►│  (JWT Token Storage)   │ ││
│  │  └─────────────────┘    └────────┬─────────┘    └────────────────────────┘ ││
│  └──────────────────────────────────┼──────────────────────────────────────────┘│
└─────────────────────────────────────┼───────────────────────────────────────────┘
                                      │ HTTP/HTTPS (Fetch API)
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         LiteLLM PROXY SERVER (FastAPI)                           │
│  ┌──────────────────────────────────────────────────────────────────────────┐   │
│  │                           API Endpoints                                   │   │
│  │  ┌────────────────┐  ┌────────────────┐  ┌────────────────────────────┐  │   │
│  │  │ /sso/*         │  │ /key/*         │  │ /team/*, /user/*, /model/* │  │   │
│  │  │ (Auth & Login) │  │ (Key Mgmt)     │  │ (Management APIs)          │  │   │
│  │  └────────────────┘  └────────────────┘  └────────────────────────────┘  │   │
│  │  ┌────────────────┐  ┌────────────────┐  ┌────────────────────────────┐  │   │
│  │  │ /global/*      │  │ /spend/*       │  │ /.well-known/*             │  │   │
│  │  │ (Analytics)    │  │ (Usage/Logs)   │  │ (UI Discovery)             │  │   │
│  │  └────────────────┘  └────────────────┘  └────────────────────────────┘  │   │
│  └──────────────────────────────────────────────────────────────────────────┘   │
│                                      │                                           │
│  ┌───────────────────┐  ┌───────────────────────┐  ┌────────────────────────┐   │
│  │ /ui (StaticFiles) │  │ Database (Prisma/PG)  │  │ LLM Providers          │   │
│  │ (_experimental/   │  │ - Keys, Teams, Users  │  │ (OpenAI, Anthropic...) │   │
│  │  out/)            │  │ - Spend Logs          │  │                        │   │
│  └───────────────────┘  └───────────────────────┘  └────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────┘
```

## Key Communication Flows

### 1. Initial App Load & URL Discovery

```
┌────────────────┐                              ┌─────────────────┐
│   Dashboard    │                              │  Proxy Server   │
│   (Browser)    │                              │                 │
└───────┬────────┘                              └────────┬────────┘
        │                                                │
        │  1. App loads (page.tsx)                       │
        │                                                │
        │  2. GET /litellm/.well-known/litellm-ui-config │
        │───────────────────────────────────────────────►│
        │                                                │
        │  3. Response: { server_root_path, proxy_base_url }
        │◄───────────────────────────────────────────────│
        │                                                │
        │  4. Update global proxyBaseUrl variable        │
        │     (used for all subsequent API calls)        │
        │                                                │
```

**Key File:** `ui/litellm-dashboard/src/components/networking.tsx:282-296`

```typescript
export const getUiConfig = async () => {
  const url = defaultProxyBaseUrl
    ? `${defaultProxyBaseUrl}/litellm/.well-known/litellm-ui-config`
    : `/litellm/.well-known/litellm-ui-config`;
  const response = await fetch(url);
  const jsonData: LiteLLMWellKnownUiConfig = await response.json();
  updateProxyBaseUrl(jsonData.server_root_path, jsonData.proxy_base_url);
  return jsonData;
};
```

### 2. Authentication Flow (SSO/Login)

```
┌────────────────┐                              ┌─────────────────┐
│   Dashboard    │                              │  Proxy Server   │
│   (Browser)    │                              │                 │
└───────┬────────┘                              └────────┬────────┘
        │                                                │
        │  1. No token → Redirect to /sso/key/generate   │
        │───────────────────────────────────────────────►│
        │                                                │
        │  2. SSO Provider Login (Google/Microsoft/etc)  │
        │◄─────────────────────────────────────────────►│
        │                                                │
        │  3. Callback: /sso/callback                    │
        │───────────────────────────────────────────────►│
        │                                                │
        │  4. Response: Set-Cookie with JWT token        │
        │     Redirect to UI with token in cookie        │
        │◄───────────────────────────────────────────────│
        │                                                │
        │  5. Dashboard reads 'token' cookie             │
        │     Decodes JWT to get:                        │
        │     - accessToken (API key)                    │
        │     - user_role, user_email, user_id           │
        │     - auth_header_name                         │
        │                                                │
```

**Key Files:**
- Backend: `litellm/proxy/management_endpoints/ui_sso.py`
- Frontend: `ui/litellm-dashboard/src/app/page.tsx:184-214`

### 3. Authenticated API Call Pattern

```
┌────────────────┐                              ┌─────────────────┐
│   Dashboard    │                              │  Proxy Server   │
│   Component    │                              │                 │
└───────┬────────┘                              └────────┬────────┘
        │                                                │
        │  1. Component calls API function               │
        │     e.g., keyListCall(accessToken, ...)        │
        │                                                │
        │  2. networking.tsx constructs request:         │
        │     URL: ${proxyBaseUrl}/key/list              │
        │     Headers: { Authorization: Bearer <token> } │
        │                                                │
        │  3. HTTP Request                               │
        │───────────────────────────────────────────────►│
        │                                                │
        │  4. Proxy validates token & returns data       │
        │◄───────────────────────────────────────────────│
        │                                                │
        │  5. React Query caches response                │
        │     Component re-renders with data             │
        │                                                │
```

## URL Configuration

### Development Mode (`NODE_ENV=development`)
```
defaultProxyBaseUrl = "http://localhost:4000"
```

### Production Mode (`NODE_ENV=production`)
```
defaultProxyBaseUrl = null  // Uses window.location.origin
// Then fetches actual URL from /.well-known/litellm-ui-config
```

### Environment Variables

| Variable | Location | Purpose |
|----------|----------|---------|
| `NODE_ENV` | `.env.*` | Determines default proxy URL |
| `NEXT_PUBLIC_BASE_URL` | `.env.*` | UI sub-path prefix (e.g., "ui/") |
| `PROXY_BASE_URL` | Server | Returned in /.well-known response |

## Complete API Endpoint Map

### Authentication & SSO
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/sso/key/generate` | GET | Initiate SSO login |
| `/sso/callback` | GET | SSO callback, sets JWT cookie |
| `/sso/get/ui_settings` | GET | Get UI configuration |

### Discovery
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/litellm/.well-known/litellm-ui-config` | GET | Get proxy base URL & server root path |
| `/.well-known/litellm-ui-config` | GET | Alias for above |
| `/public/providers/fields` | GET | Provider credential field metadata |
| `/public/model_hub/info` | GET | Public model hub information |
| `/openapi.json` | GET | OpenAPI schema |

### Key Management
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/key/generate` | POST | Create new API key |
| `/key/delete` | POST | Delete API key |
| `/key/update` | POST | Update API key |
| `/key/list` | GET | List API keys |
| `/key/info` | GET | Get key details |
| `/v2/key/info` | POST | Get key info (v2) |
| `/key/aliases` | GET | List key aliases |
| `/key/{key}/regenerate` | POST | Regenerate API key |
| `/key/service-account/generate` | POST | Create service account key |

### User Management
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/user/new` | POST | Create new user |
| `/user/delete` | POST | Delete user(s) |
| `/user/update` | POST | Update user |
| `/user/bulk_update` | POST | Bulk update users |
| `/user/list` | GET | List users |
| `/user/info` | GET | Get user info |
| `/user/filter/ui` | GET | Filter users for UI |
| `/user/daily/activity` | GET | User daily activity |
| `/user/daily/activity/aggregated` | GET | Aggregated user activity |
| `/user/get_users` | GET | Get users by role |
| `/user/available_roles` | GET | List available roles |
| `/user/request_model` | POST | Request model access |
| `/user/get_requests` | GET | Get model requests |
| `/user/available_users` | GET | List available users |

### Team Management
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/team/new` | POST | Create new team |
| `/team/delete` | POST | Delete team |
| `/team/update` | POST | Update team |
| `/team/list` | GET | List teams |
| `/v2/team/list` | GET | List teams (v2) |
| `/team/info` | GET | Get team info |
| `/team/available` | GET | List available teams |
| `/team/member_add` | POST | Add team member |
| `/team/bulk_member_add` | POST | Bulk add members |
| `/team/member_update` | POST | Update team member |
| `/team/member_delete` | POST | Remove team member |
| `/team/daily/activity` | GET | Team daily activity |
| `/team/permissions_list` | GET | List team permissions |
| `/team/permissions_update` | POST | Update team permissions |

### Organization Management
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/organization/new` | POST | Create organization |
| `/organization/delete` | DELETE | Delete organization |
| `/organization/update` | PATCH | Update organization |
| `/organization/list` | GET | List organizations |
| `/organization/info` | GET | Get organization info |
| `/organization/member/add` | POST | Add org member |
| `/organization/member/delete` | DELETE | Remove org member |
| `/organization/member/update` | PATCH | Update org member |

### Model Management
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/model/new` | POST | Create model |
| `/model/delete` | POST | Delete model |
| `/model/update` | POST | Update model |
| `/model/{id}/update` | PATCH | Patch update model |
| `/model/settings` | GET | Get model settings |
| `/v1/model/info` | GET | Get model info (v1) |
| `/v2/model/info` | GET | Get model info (v2) |
| `/model/metrics` | GET | Model metrics |
| `/model/streaming_metrics` | GET | Streaming metrics |
| `/model/metrics/slow_responses` | GET | Slow response metrics |
| `/model/metrics/exceptions` | GET | Exception metrics |
| `/model_group/make_public` | POST | Make model group public |

### Analytics & Spend
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/global/spend` | GET | Total spend |
| `/global/spend/logs` | GET | Spend logs |
| `/global/spend/teams` | GET | Team spend |
| `/global/spend/tags` | GET | Tag-based spend |
| `/global/spend/all_tag_names` | GET | All tag names |
| `/global/spend/end_users` | GET | End user spend |
| `/global/spend/provider` | GET | Provider spend |
| `/global/spend/keys` | GET | Top keys by spend |
| `/global/spend/models` | GET | Top models by spend |
| `/global/activity` | GET | Global activity |
| `/global/activity/cache_hits` | GET | Cache hit activity |
| `/global/activity/model` | GET | Model activity |
| `/global/activity/exceptions` | GET | Exception activity |
| `/global/activity/exceptions/deployment` | GET | Deployment exceptions |
| `/global/predict/spend/logs` | POST | Predict spend |
| `/spend/logs` | GET | Spend logs |
| `/spend/logs/ui` | GET | Spend logs for UI |
| `/spend/logs/ui/{logId}` | GET | Single log detail |
| `/spend/logs/session/ui` | GET | Session logs |
| `/spend/users` | GET | User spend |

### Settings & Configuration
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/callbacks/configs` | GET | Callback configurations |
| `/config/callbacks` | GET/POST | Manage callbacks |
| `/config/general_settings` | GET | General settings |
| `/router/settings` | GET | Router settings |
| `/cache/settings` | GET | Cache settings |
| `/cache/settings/update` | POST | Update cache settings |
| `/cache/test_connection` | POST | Test cache connection |
| `/pass_through_endpoints/*` | GET/POST/DELETE | Pass-through endpoints |

### Health & Monitoring
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/health/model/{model}` | GET | Model health check |
| `/cache/health` | GET | Cache health |
| `/health/history` | GET | Health history |

### Additional Features
| Endpoint | Method | Description |
|----------|--------|-------------|
| `/budget/*` | Various | Budget management |
| `/invitation/*` | Various | User invitations |
| `/credential/*` | Various | Credential management |
| `/guardrails/*` | Various | Guardrails configuration |
| `/tag/*` | Various | Tag management |
| `/mcp/*` | Various | MCP server management |
| `/prompts/*` | Various | Prompt management |
| `/transform_request` | POST | Transform request |

## Running UI and Gateway Separately

### Option 1: Separate Deployments with CORS

**Proxy Server (Gateway)**
```bash
# Start proxy on port 4000
litellm --config config.yaml --port 4000

# Or with environment variables:
export PROXY_BASE_URL="https://gateway.example.com"
export LITELLM_MASTER_KEY="sk-..."
```

**Dashboard UI (Separate Server)**
```bash
cd ui/litellm-dashboard

# For development:
NEXT_PUBLIC_BASE_URL="" npm run dev
# UI will call http://localhost:4000 by default

# For production build pointing to external gateway:
# The UI will auto-discover the proxy URL from /.well-known endpoint
npm run build
npm run start
```

### Option 2: Configure Proxy Base URL

The UI automatically discovers the proxy URL via the `/.well-known/litellm-ui-config` endpoint. To override:

**On the Proxy Server**, set these environment variables:
```bash
export PROXY_BASE_URL="https://your-gateway.example.com"
export SERVER_ROOT_PATH="/api/v1"  # Optional path prefix
```

### Option 3: Nginx Reverse Proxy Setup

```nginx
# UI served at root
location / {
    proxy_pass http://ui-server:3000;
}

# API calls to gateway
location /api/ {
    proxy_pass http://gateway-server:4000/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

Then configure the proxy to return the correct base URL:
```bash
export PROXY_BASE_URL="https://your-domain.com/api"
```

## Authentication Header Configuration

The UI supports configurable authentication headers:

```typescript
// Default header
let globalLitellmHeaderName: string = "Authorization";

// Can be changed via JWT token's auth_header_name field
export function setGlobalLitellmHeaderName(headerName: string = "Authorization") {
  globalLitellmHeaderName = headerName;
}
```

This is set from the JWT token when the user logs in (`page.tsx:273-275`).

## Key Files Reference

| File | Purpose |
|------|---------|
| `ui/litellm-dashboard/src/components/networking.tsx` | Central API client (150+ functions) |
| `ui/litellm-dashboard/src/app/page.tsx` | Main entry, auth flow, routing |
| `ui/litellm-dashboard/.env.development` | Dev environment config |
| `ui/litellm-dashboard/.env.production` | Production environment config |
| `litellm/proxy/proxy_server.py` | Main proxy server, UI static serving |
| `litellm/proxy/discovery_endpoints/ui_discovery_endpoints.py` | /.well-known endpoint |
| `litellm/proxy/management_endpoints/ui_sso.py` | SSO authentication routes |
| `litellm/proxy/_experimental/out/` | Built UI static files |

## Token Structure (JWT)

The JWT token stored in cookies contains:
```json
{
  "key": "sk-...",           // API access token
  "user_id": "user_123",
  "user_role": "proxy_admin",
  "user_email": "user@example.com",
  "auth_header_name": "Authorization",
  "premium_user": true,
  "login_method": "sso",
  "disabled_non_admin_personal_key_creation": false,
  "exp": 1234567890
}
```

## Summary

To run the UI and Gateway separately:

1. **Gateway**: Deploy LiteLLM proxy with `PROXY_BASE_URL` environment variable set
2. **UI**: Build and deploy the Next.js app from `ui/litellm-dashboard`
3. **Discovery**: The UI will call `/.well-known/litellm-ui-config` to discover the gateway URL
4. **CORS**: Ensure CORS is configured on the gateway to allow requests from the UI domain
5. **Auth**: Users authenticate via SSO through the gateway, which sets a JWT cookie
