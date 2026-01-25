# Design Document: Enterprise Implementation Review and Improvement

## Overview

This design document provides a comprehensive analysis of the architectural differences between the original BerriAI enterprise module (litellm_enterprise-0.1.27) and the custom enterprise implementation (litellm_custom_enterprise). It identifies critical integration issues, missing features, and provides detailed recommendations for aligning the custom implementation with LiteLLM's architecture.

### Key Findings

The analysis reveals fundamental architectural mismatches:

1. **Integration Pattern**: Original uses try/except imports for seamless integration; custom uses explicit setup functions creating isolation
2. **Hook System**: Original extends CustomLogger for request interception; custom uses FastAPI middleware running at wrong lifecycle stage
3. **Callback Controls**: Original implements dynamic callback disabling; custom has no equivalent
4. **Managed Files**: Original has sophisticated unified file ID system; custom completely lacks this
5. **Guardrails**: Original has secret detection, Llama Guard, LLM Guard; custom has none
6. **Logging**: Original extends StandardLoggingPayloadSetup; custom creates parallel audit system
7. **Router Registration**: Original uses single aggregated router; custom returns dictionary of routers
8. **Configuration**: Original uses EnterpriseProxyConfig class; custom uses dataclass
9. **Database Schema**: Original extends main schema; custom has separate schema file
10. **Management Endpoints**: Original extends existing endpoints; custom creates parallel /custom endpoints

### Impact Assessment

**Critical Issues** (System Breaking):
- Missing hook system prevents proper request/response transformation
- Middleware vs hooks mismatch causes lifecycle issues
- Separate database schema causes migration conflicts
- Missing managed files breaks multi-provider file operations

**High Priority Issues** (Feature Gaps):
- No callback controls limits observability flexibility
- No guardrails creates security vulnerabilities
- Parallel endpoints create maintenance burden
- Configuration pattern mismatch complicates integration

**Medium Priority Issues** (Technical Debt):
- Logging integration incomplete
- Router registration pattern inconsistent
- Premium user checks missing
- Documentation gaps

## Architecture

### Current Architecture Comparison

#### Original Enterprise Architecture

```
LiteLLM Core
├── Try/Except Imports (seamless integration)
│   ├── from litellm_enterprise.proxy.hooks import _PROXY_LiteLLMManagedFiles
│   ├── from litellm_enterprise.enterprise_callbacks import EnterpriseCallbackControls
│   └── from litellm_enterprise.proxy import EnterpriseProxyConfig
│
├── Hook System (CustomLogger-based)
│   ├── _PROXY_LiteLLMManagedFiles extends CustomLogger
│   │   ├── async_pre_call_hook (request transformation)
│   │   ├── async_post_call_success_hook (response transformation)
│   │   ├── async_filter_deployments (deployment selection)
│   │   └── async_pre_call_deployment_hook (deployment-specific mods)
│   │
│   └── Registered in litellm.callbacks list
│
├── Callback Controls
│   ├── EnterpriseCallbackControls.is_callback_disabled_dynamically()
│   ├── Checks x-litellm-disable-callbacks header
│   ├── Checks litellm_disabled_callbacks in request body
│   └── Validates premium_user status
│
├── Guardrails (CustomGuardrail-based)
│   ├── _ENTERPRISE_SecretDetection
│   ├── _ENTERPRISE_LlamaGuard
│   └── _ENTERPRISE_LLMGuard
│
├── Management Endpoint Extensions
│   ├── key_management_endpoints.py (extends existing)
│   ├── internal_user_endpoints.py (extends existing)
│   └── audit_logging_endpoints.py (new endpoints)
│
├── Configuration
│   ├── EnterpriseProxyConfig class
│   ├── load_enterprise_config() method
│   └── Integrates with general_settings
│
└── Router Aggregation
    └── enterprise_routes.py (single router)
        ├── router.include_router(email_events_router)
        ├── router.include_router(audit_logging_router)
        └── router.include_router(management_endpoints_router)
```

#### Custom Enterprise Architecture

```
LiteLLM Proxy
├── Explicit Setup (isolated integration)
│   ├── setup_custom_enterprise(app, prisma_client, config)
│   └── get_custom_enterprise_routers() returns dict
│
├── Middleware System (FastAPI-based)
│   ├── TenantMiddleware (HTTP level)
│   │   ├── Runs before routing
│   │   ├── No access to model/deployment info
│   │   └── Cannot transform LLM requests
│   │
│   └── RateLimitMiddleware (HTTP level)
│       ├── Runs before routing
│       └── Limited to HTTP-level rate limiting
│
├── Callback System (Separate)
│   ├── CostTracker (extends CustomLogger)
│   └── AuditLogger (separate system, not CustomLogger)
│
├── NO Callback Controls
│   └── Cannot disable callbacks dynamically
│
├── NO Guardrails
│   └── No secret detection or content moderation
│
├── Parallel Endpoints
│   ├── /custom/organizations (parallel to core)
│   ├── /custom/teams (parallel to core)
│   ├── /custom/users (parallel to core)
│   └── /custom/billing (new)
│
├── Configuration
│   ├── CustomEnterpriseConfig dataclass
│   ├── setup_custom_enterprise() function
│   └── Separate from core config loading
│
└── Router Dictionary
    └── get_custom_enterprise_routers() returns:
        ├── {"multi_tenant": mt_router}
        ├── {"auth": auth_router}
        ├── {"billing": billing_router}
        └── ... (8 separate routers)
```

### Target Architecture (Aligned with Original)

```
LiteLLM Core
├── Try/Except Imports
│   ├── from litellm_custom_enterprise.proxy.hooks import CustomEnterpriseHooks
│   ├── from litellm_custom_enterprise.callbacks import CustomCallbackControls
│   └── from litellm_custom_enterprise.proxy import CustomEnterpriseProxyConfig
│
├── Hook System (CustomLogger-based)
│   ├── CustomEnterpriseHooks extends CustomLogger
│   │   ├── async_pre_call_hook
│   │   │   ├── Tenant context extraction
│   │   │   ├── Rate limit checking (pre-request)
│   │   │   ├── Secret detection (input)
│   │   │   └── Request transformation
│   │   │
│   │   ├── async_post_call_success_hook
│   │   │   ├── Cost tracking
│   │   │   ├── Usage recording
│   │   │   ├── Audit logging
│   │   │   └── Response transformation
│   │   │
│   │   ├── async_filter_deployments
│   │   │   ├── Tenant-specific deployment filtering
│   │   │   └── Organization-level routing
│   │   │
│   │   └── async_pre_call_deployment_hook
│   │       └── Deployment-specific modifications
│   │
│   └── Registered in litellm.callbacks list
│
├── Callback Controls
│   ├── CustomCallbackControls.is_callback_disabled_dynamically()
│   ├── Supports x-litellm-disable-callbacks header
│   └── Validates premium_user status
│
├── Guardrails (CustomGuardrail-based)
│   ├── CustomSecretDetection extends CustomGuardrail
│   ├── CustomLlamaGuard extends CustomGuardrail
│   └── CustomLLMGuard extends CustomGuardrail
│
├── Management Endpoint Extensions
│   ├── Extend existing /key endpoints with tenant isolation
│   ├── Extend existing /user endpoints with organization support
│   ├── Extend existing /team endpoints with multi-tenant features
│   └── Add new /audit endpoints
│
├── Configuration
│   ├── CustomEnterpriseProxyConfig class
│   ├── async load_custom_enterprise_config(general_settings)
│   └── Integrates with proxy_server.py config loading
│
├── Router Aggregation
│   └── custom_enterprise_routes.py (single router)
│       ├── router.include_router(multi_tenant_router)
│       ├── router.include_router(auth_router)
│       ├── router.include_router(billing_router)
│       └── router.include_router(audit_router)
│
└── Minimal Middleware (HTTP-level only)
    └── AuthenticationMiddleware (if needed for SSO)
        └── Runs before routing for HTTP auth only
```

## Components and Interfaces

### 1. Hook System Component

**Purpose**: Intercept and transform LLM requests/responses at the correct lifecycle stage

**Interface**:
```python
class CustomEnterpriseHooks(CustomLogger):
    """
    Enterprise hook system that extends CustomLogger for request/response interception.
    Runs after routing decisions, has access to model/deployment info.
    """
    
    def __init__(
        self,
        internal_usage_cache: InternalUsageCache,
        prisma_client: PrismaClient,
        redis_client: Optional[RedisClient] = None
    ):
        super().__init__()
        self.internal_usage_cache = internal_usage_cache
        self.prisma_client = prisma_client
        self.redis_client = redis_client
        self.tenant_manager = TenantManager(prisma_client)
        self.rate_limiter = RateLimiter(redis_client, prisma_client)
        self.cost_tracker = CostTracker(prisma_client)
        self.audit_logger = AuditLogger(prisma_client)
    
    async def async_pre_call_hook(
        self,
        user_api_key_dict: UserAPIKeyAuth,
        cache: DualCache,
        data: Dict,
        call_type: CallTypesLiteral,
    ) -> Union[Exception, str, Dict, None]:
        """
        Pre-call hook runs before LLM call, after routing.
        
        Responsibilities:
        - Extract tenant context from user_api_key_dict
        - Check rate limits (RPM check, TPM tracked post-call)
        - Run secret detection guardrails
        - Transform request data
        - Validate tenant access to resources
        
        Returns:
        - Modified data dict or Exception to abort call
        """
        # Extract tenant context
        tenant_id = await self._extract_tenant_id(user_api_key_dict)
        organization_id = await self._extract_organization_id(user_api_key_dict)
        
        # Store in data for downstream use
        data["litellm_metadata"] = data.get("litellm_metadata", {})
        data["litellm_metadata"]["tenant_id"] = tenant_id
        data["litellm_metadata"]["organization_id"] = organization_id
        
        # Check rate limits (RPM)
        rate_limit_result = await self.rate_limiter.check_rate_limit(
            tenant_id=tenant_id,
            organization_id=organization_id,
            user_id=user_api_key_dict.user_id,
            check_rpm=True,
            check_tpm=False  # TPM checked post-call
        )
        if not rate_limit_result.allowed:
            raise RateLimitExceeded(rate_limit_result.message)
        
        # Run secret detection
        if "messages" in data:
            data = await self._run_secret_detection(data)
        
        return data
    
    async def async_post_call_success_hook(
        self,
        data: Dict,
        user_api_key_dict: UserAPIKeyAuth,
        response: LLMResponseTypes
    ) -> Any:
        """
        Post-call hook runs after successful LLM call.
        
        Responsibilities:
        - Track costs and usage
        - Update TPM rate limits
        - Log audit events
        - Transform response if needed
        
        Returns:
        - Modified response or original response
        """
        # Extract tenant context
        tenant_id = data.get("litellm_metadata", {}).get("tenant_id")
        organization_id = data.get("litellm_metadata", {}).get("organization_id")
        
        # Track costs
        await self.cost_tracker.track_cost(
            tenant_id=tenant_id,
            organization_id=organization_id,
            user_id=user_api_key_dict.user_id,
            response=response,
            model=data.get("model"),
        )
        
        # Update TPM rate limits
        if hasattr(response, "usage"):
            await self.rate_limiter.update_token_usage(
                tenant_id=tenant_id,
                organization_id=organization_id,
                user_id=user_api_key_dict.user_id,
                tokens=response.usage.total_tokens
            )
        
        # Log audit event
        await self.audit_logger.log_event(
            event_type="llm_call_success",
            tenant_id=tenant_id,
            organization_id=organization_id,
            user_id=user_api_key_dict.user_id,
            metadata={
                "model": data.get("model"),
                "call_type": data.get("call_type"),
                "response_id": getattr(response, "id", None)
            }
        )
        
        return response
    
    async def async_filter_deployments(
        self,
        model: str,
        healthy_deployments: List,
        messages: Optional[List[AllMessageValues]],
        request_kwargs: Optional[Dict] = None,
        parent_otel_span: Optional[Span] = None,
    ) -> List[Dict]:
        """
        Filter deployments based on tenant/organization access.
        
        Allows tenant-specific model routing and organization-level
        deployment restrictions.
        """
        if request_kwargs is None:
            return healthy_deployments
        
        tenant_id = request_kwargs.get("litellm_metadata", {}).get("tenant_id")
        organization_id = request_kwargs.get("litellm_metadata", {}).get("organization_id")
        
        if not tenant_id:
            return healthy_deployments
        
        # Filter deployments based on tenant access
        allowed_deployments = await self.tenant_manager.get_allowed_deployments(
            tenant_id=tenant_id,
            organization_id=organization_id,
            model=model
        )
        
        if not allowed_deployments:
            return healthy_deployments
        
        return [
            deployment for deployment in healthy_deployments
            if deployment.get("model_info", {}).get("id") in allowed_deployments
        ]
    
    async def async_pre_call_deployment_hook(
        self,
        kwargs: Dict[str, Any],
        call_type: Optional[CallTypes]
    ) -> Optional[dict]:
        """
        Modify request just before sending to specific deployment.
        
        Allows deployment-specific transformations.
        """
        # Add tenant-specific headers or parameters
        tenant_id = kwargs.get("litellm_metadata", {}).get("tenant_id")
        if tenant_id:
            kwargs["extra_headers"] = kwargs.get("extra_headers", {})
            kwargs["extra_headers"]["X-Tenant-ID"] = tenant_id
        
        return kwargs
```

**Integration Points**:
- Registered in `litellm.callbacks` list during module import
- Accessed by LiteLLM core during request processing
- Receives StandardLoggingPayload with all call metadata

### 2. Callback Controls Component

**Purpose**: Allow dynamic disabling of callbacks via headers or request body

**Interface**:
```python
class CustomCallbackControls:
    """
    Controls for dynamically disabling callbacks per request.
    Follows original enterprise pattern.
    """
    
    @staticmethod
    def is_callback_disabled_dynamically(
        callback: litellm.CALLBACK_TYPES,
        litellm_params: dict,
        standard_callback_dynamic_params: StandardCallbackDynamicParams
    ) -> bool:
        """
        Check if callback should be disabled for this request.
        
        Checks:
        1. x-litellm-disable-callbacks header
        2. litellm_disabled_callbacks in request body
        3. premium_user status
        4. litellm.allow_dynamic_callback_disabling setting
        
        Returns:
        - True if callback should be disabled
        - False if callback should run
        """
        disabled_callbacks = CustomCallbackControls.get_disabled_callbacks(
            litellm_params,
            standard_callback_dynamic_params
        )
        
        if disabled_callbacks is None:
            return False
        
        # Check premium user status
        if not CustomCallbackControls._should_allow_dynamic_callback_disabling():
            return False
        
        # Check if this specific callback is disabled
        if isinstance(callback, str):
            return callback.lower() in disabled_callbacks
        elif isinstance(callback, CustomLogger):
            from litellm.litellm_core_utils.custom_logger_registry import (
                CustomLoggerRegistry,
            )
            callback_str = CustomLoggerRegistry.get_callback_str_from_class_type(
                callback.__class__
            )
            if callback_str:
                return callback_str.lower() in disabled_callbacks
        
        return False
    
    @staticmethod
    def get_disabled_callbacks(
        litellm_params: dict,
        standard_callback_dynamic_params: StandardCallbackDynamicParams
    ) -> Optional[List[str]]:
        """
        Extract disabled callbacks from headers or request body.
        """
        from litellm.constants import X_LITELLM_DISABLE_CALLBACKS
        from litellm.litellm_core_utils.llm_request_utils import (
            get_proxy_server_request_headers,
        )
        
        # Check headers
        request_headers = get_proxy_server_request_headers(litellm_params)
        disabled_callbacks = request_headers.get(X_LITELLM_DISABLE_CALLBACKS, None)
        if disabled_callbacks:
            return [cb.strip().lower() for cb in disabled_callbacks.split(",")]
        
        # Check request body
        if standard_callback_dynamic_params.get("litellm_disabled_callbacks"):
            return standard_callback_dynamic_params["litellm_disabled_callbacks"]
        
        return None
    
    @staticmethod
    def _should_allow_dynamic_callback_disabling() -> bool:
        """
        Check if dynamic callback disabling is allowed.
        Requires premium_user and litellm.allow_dynamic_callback_disabling.
        """
        import litellm
        from litellm.proxy.proxy_server import premium_user
        
        if litellm.allow_dynamic_callback_disabling is not True:
            return False
        
        if not premium_user:
            verbose_logger.warning(
                "Disabling callbacks using request headers is an enterprise feature"
            )
            return False
        
        return True
```

**Integration Points**:
- Called by LiteLLM core before invoking each callback
- Integrated into callback execution loop
- Requires try/except import in LiteLLM core

### 3. Guardrails Component

**Purpose**: Provide security and content moderation features

**Interface**:
```python
class CustomSecretDetection(CustomGuardrail):
    """
    Secret detection guardrail using detect-secrets library.
    Scans input for API keys, tokens, credentials and redacts them.
    """
    
    def __init__(self, detect_secrets_config: Optional[dict] = None, **kwargs):
        self.user_defined_detect_secrets_config = detect_secrets_config
        super().__init__(**kwargs)
    
    async def should_run_check(self, user_api_key_dict: UserAPIKeyAuth) -> bool:
        """
        Check if guardrail should run for this user/key.
        Allows per-user/key disabling via permissions.
        """
        if user_api_key_dict.permissions:
            if "hide_secrets" in user_api_key_dict.permissions:
                return user_api_key_dict.permissions["hide_secrets"] is not False
        return True
    
    async def async_pre_call_hook(
        self,
        user_api_key_dict: UserAPIKeyAuth,
        cache: DualCache,
        data: dict,
        call_type: str,
    ):
        """
        Scan input for secrets and redact them.
        Runs before LLM call.
        """
        if not await self.should_run_check(user_api_key_dict):
            return
        
        # Scan messages
        if "messages" in data and isinstance(data["messages"], list):
            for message in data["messages"]:
                if "content" in message and isinstance(message["content"], str):
                    detected_secrets = self.scan_message_for_secrets(
                        message["content"]
                    )
                    for secret in detected_secrets:
                        message["content"] = message["content"].replace(
                            secret["value"], "[REDACTED]"
                        )
                    if detected_secrets:
                        verbose_logger.warning(
                            f"Detected and redacted secrets: "
                            f"{[s['type'] for s in detected_secrets]}"
                        )
        
        # Scan prompt
        if "prompt" in data:
            if isinstance(data["prompt"], str):
                detected_secrets = self.scan_message_for_secrets(data["prompt"])
                for secret in detected_secrets:
                    data["prompt"] = data["prompt"].replace(
                        secret["value"], "[REDACTED]"
                    )
        
        # Scan input (for embeddings)
        if "input" in data:
            if isinstance(data["input"], str):
                detected_secrets = self.scan_message_for_secrets(data["input"])
                for secret in detected_secrets:
                    data["input"] = data["input"].replace(
                        secret["value"], "[REDACTED]"
                    )
            elif isinstance(data["input"], list):
                for idx, item in enumerate(data["input"]):
                    if isinstance(item, str):
                        detected_secrets = self.scan_message_for_secrets(item)
                        for secret in detected_secrets:
                            data["input"][idx] = item.replace(
                                secret["value"], "[REDACTED]"
                            )
        
        return data
    
    def scan_message_for_secrets(self, message_content: str) -> List[Dict]:
        """
        Scan message content for secrets using detect-secrets.
        Returns list of detected secrets with type and value.
        """
        from detect_secrets import SecretsCollection
        from detect_secrets.settings import transient_settings
        import tempfile
        import os
        
        # Write to temp file for scanning
        temp_file = tempfile.NamedTemporaryFile(delete=False)
        temp_file.write(message_content.encode("utf-8"))
        temp_file.close()
        
        secrets = SecretsCollection()
        detect_secrets_config = (
            self.user_defined_detect_secrets_config
            or self._get_default_config()
        )
        
        with transient_settings(detect_secrets_config):
            secrets.scan_file(temp_file.name)
        
        os.remove(temp_file.name)
        
        detected_secrets = []
        for file in secrets.files:
            for found_secret in secrets[file]:
                if found_secret.secret_value:
                    detected_secrets.append({
                        "type": found_secret.type,
                        "value": found_secret.secret_value
                    })
        
        return detected_secrets
```

**Integration Points**:
- Registered in `litellm.callbacks` or `litellm.guardrails` list
- Runs before LLM calls via async_pre_call_hook
- Can be disabled per user via permissions

### 4. Configuration Component

**Purpose**: Load and manage enterprise configuration

**Interface**:
```python
class CustomEnterpriseProxyConfig:
    """
    Configuration loader for custom enterprise module.
    Follows original enterprise pattern.
    """
    
    async def load_custom_enterprise_config(
        self,
        general_settings: dict
    ) -> None:
        """
        Load enterprise configuration from general_settings.
        Called by proxy_server.py during startup.
        
        Args:
            general_settings: Dict from config.yaml general_settings section
        """
        # Load multi-tenant settings
        multi_tenant_settings = general_settings.get("multi_tenant_settings", {})
        if multi_tenant_settings.get("enabled"):
            await self._setup_multi_tenant(multi_tenant_settings)
        
        # Load SSO settings
        sso_settings = general_settings.get("sso_settings", {})
        if sso_settings.get("enabled"):
            await self._setup_sso(sso_settings)
        
        # Load billing settings
        billing_settings = general_settings.get("billing_settings", {})
        if billing_settings.get("enabled"):
            await self._setup_billing(billing_settings)
        
        # Load rate limiting settings
        rate_limit_settings = general_settings.get("rate_limit_settings", {})
        if rate_limit_settings.get("enabled"):
            await self._setup_rate_limiting(rate_limit_settings)
        
        # Load audit settings
        audit_settings = general_settings.get("audit_settings", {})
        if audit_settings.get("enabled"):
            await self._setup_audit(audit_settings)
        
        # Load guardrail settings
        guardrail_settings = general_settings.get("guardrail_settings", {})
        if guardrail_settings.get("enabled"):
            await self._setup_guardrails(guardrail_settings)
    
    async def _setup_multi_tenant(self, settings: dict) -> None:
        """Setup multi-tenant features."""
        pass
    
    async def _setup_sso(self, settings: dict) -> None:
        """Setup SSO integration."""
        pass
    
    async def _setup_billing(self, settings: dict) -> None:
        """Setup billing and cost tracking."""
        pass
    
    async def _setup_rate_limiting(self, settings: dict) -> None:
        """Setup rate limiting."""
        pass
    
    async def _setup_audit(self, settings: dict) -> None:
        """Setup audit logging."""
        pass
    
    async def _setup_guardrails(self, settings: dict) -> None:
        """Setup guardrails."""
        pass
```

**Integration Points**:
- Imported via try/except in proxy_server.py
- Called during proxy startup
- Integrates with existing config loading

### 5. Router Aggregation Component

**Purpose**: Provide single router for all enterprise endpoints

**Interface**:
```python
# custom_enterprise_routes.py

from fastapi import APIRouter

router = APIRouter()

# Import all feature routers
from litellm_custom_enterprise.multi_tenant.endpoints import (
    router as multi_tenant_router
)
from litellm_custom_enterprise.auth.endpoints import router as auth_router
from litellm_custom_enterprise.billing.endpoints import router as billing_router
from litellm_custom_enterprise.rate_limiting.endpoints import (
    router as rate_limiting_router
)
from litellm_custom_enterprise.audit.endpoints import router as audit_router
from litellm_custom_enterprise.secrets.endpoints import router as secrets_router
from litellm_custom_enterprise.dashboard.endpoints import router as dashboard_router
from litellm_custom_enterprise.common.health import router as health_router

# Aggregate all routers
router.include_router(multi_tenant_router)
router.include_router(auth_router)
router.include_router(billing_router)
router.include_router(rate_limiting_router)
router.include_router(audit_router)
router.include_router(secrets_router)
router.include_router(dashboard_router)
router.include_router(health_router)
```

**Integration Points**:
- Imported in proxy_server.py
- Registered with app.include_router(custom_enterprise_routes.router)
- Single import point for all enterprise endpoints

## Data Models

### Tenant Context Model

```python
@dataclass
class TenantContext:
    """
    Tenant context extracted from user_api_key_dict.
    Stored in litellm_metadata for downstream use.
    """
    tenant_id: str
    organization_id: Optional[str]
    user_id: str
    team_id: Optional[str]
    permissions: Dict[str, Any]
    metadata: Dict[str, Any]
```

### Rate Limit Result Model

```python
@dataclass
class RateLimitResult:
    """
    Result of rate limit check.
    """
    allowed: bool
    message: Optional[str]
    retry_after: Optional[int]  # seconds
    current_usage: Dict[str, int]  # {"rpm": 10, "tpm": 1000}
    limits: Dict[str, int]  # {"rpm": 100, "tpm": 10000}
```

### Audit Event Model

```python
class AuditEvent(BaseModel):
    """
    Audit event stored in database.
    """
    id: str
    event_type: str  # "llm_call_success", "llm_call_failure", "auth_failure", etc.
    tenant_id: Optional[str]
    organization_id: Optional[str]
    user_id: Optional[str]
    timestamp: datetime
    metadata: Dict[str, Any]
    ip_address: Optional[str]
    user_agent: Optional[str]
```

### Cost Tracking Model

```python
class CostRecord(BaseModel):
    """
    Cost record for billing.
    """
    id: str
    tenant_id: Optional[str]
    organization_id: Optional[str]
    user_id: str
    model: str
    call_type: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost: Decimal
    timestamp: datetime
    metadata: Dict[str, Any]
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*


### Property Reflection

After analyzing all acceptance criteria, I've identified the following testable properties. Many criteria are about documentation, code structure, or analysis rather than runtime behavior. Here's the reflection on potential redundancies:

**Redundancy Analysis**:
- Properties 2.3-2.6 (hook method implementations) can be combined into a single comprehensive property about hook lifecycle
- Properties 3.3-3.4 (callback disabling by string/class) can be combined into one property about callback identification
- Properties 5.2-5.4 (log payload fields) can be combined into one property about complete log payload
- Properties 12.3-12.5 (callback event methods) can be combined into one property about callback lifecycle
- Properties 13.3-13.5 (notification triggers) can be combined into one property about event-based notifications
- Properties 15.3-15.4 (premium feature disabling) can be combined into one property about premium gating

**Properties to Keep** (after consolidation):
1. Hook system integration and lifecycle
2. Callback controls with header/body parsing
3. Managed files unified ID system
4. Logging payload completeness
5. Secret detection and redaction
6. Authorization and access control
7. Configuration loading
8. Premium user gating
9. Graceful degradation without enterprise module

### Correctness Properties

Property 1: Hook Lifecycle Integration
*For any* LLM request processed through the proxy, the enterprise hook system should be invoked at all lifecycle stages (pre-call, post-call-success, filter-deployments, pre-call-deployment) in the correct order, with access to model and deployment information.
**Validates: Requirements 2.1, 2.3, 2.4, 2.5, 2.6**

Property 2: Callback Controls Header Parsing
*For any* request with x-litellm-disable-callbacks header containing comma-separated callback names, the system should correctly parse the header and disable only the specified callbacks when premium_user is True and litellm.allow_dynamic_callback_disabling is True.
**Validates: Requirements 3.1, 3.2, 3.5, 3.6, 3.8**

Property 3: Callback Controls Request Body Parsing
*For any* request with litellm_disabled_callbacks in the request body, the system should correctly parse the list and disable the specified callbacks with the same authorization checks as header-based disabling.
**Validates: Requirements 3.2, 3.7**

Property 4: Callback Identification Consistency
*For any* callback (whether specified as string name or CustomLogger instance), the system should consistently identify and disable it when it appears in the disabled callbacks list.
**Validates: Requirements 3.3, 3.4**

Property 5: Unified File ID Round Trip
*For any* file uploaded through the managed files system, creating a unified file ID and then retrieving the provider-specific file ID for a given model should return the correct provider-specific ID that was originally stored.
**Validates: Requirements 4.1, 4.2, 4.4**

Property 6: Managed Files Dual Storage
*For any* file stored through the managed files system, the file object and mappings should be retrievable from both cache and database, with consistent data in both locations.
**Validates: Requirements 4.3**

Property 7: Managed Files Access Control
*For any* user attempting to access a managed file, the system should only allow access if the user created the file or has explicit permissions, and should filter file listings to show only accessible files.
**Validates: Requirements 4.6, 4.7**

Property 8: Managed Files CRUD Operations
*For any* managed file, all CRUD operations (create, retrieve, delete, content, list) should work correctly with unified file IDs, transforming to provider-specific IDs as needed.
**Validates: Requirements 4.5**

Property 9: Storage Backend Base64 Conversion
*For any* managed file stored in a storage backend (S3, GCS) when used with Vertex AI or Gemini models, the system should automatically download the file and convert it to base64 format in the request.
**Validates: Requirements 4.9**

Property 10: Logging Payload Completeness
*For any* logging event triggered by an enterprise hook, the StandardLoggingPayload should include tenant_id, organization_id, and cost_tracking_metadata fields when available from the request context.
**Validates: Requirements 5.2, 5.3, 5.4**

Property 11: Secret Detection and Redaction
*For any* input (messages, prompt, or input field) containing secrets detected by the detect-secrets library, the system should redact all detected secrets with [REDACTED] before sending to the LLM provider.
**Validates: Requirements 6.2, 6.3**

Property 12: Guardrail Permission Gating
*For any* user with guardrails disabled in their permissions, the guardrail checks should not run, and input should pass through unmodified.
**Validates: Requirements 6.7, 6.8**

Property 13: Secret Detection Logging
*For any* input where secrets are detected and redacted, the system should log a warning message indicating the types of secrets that were redacted.
**Validates: Requirements 6.9**

Property 14: Endpoint Authentication Consistency
*For any* enterprise endpoint, the authentication and authorization requirements should be identical to the corresponding core endpoint (if extending) or follow the same authentication pattern as core endpoints (if new).
**Validates: Requirements 7.5**

Property 15: Backward Compatibility Without Enterprise
*For any* LiteLLM proxy deployment without the enterprise module installed, all core functionality should work correctly without errors or degraded performance.
**Validates: Requirements 7.6, 16.2**

Property 16: Configuration Loading from General Settings
*For any* valid general_settings dictionary containing enterprise configuration, the EnterpriseProxyConfig.load_enterprise_config() method should successfully load all settings without errors.
**Validates: Requirements 9.3**

Property 17: Environment Variable Configuration
*For any* enterprise configuration value that can be set via environment variable, setting the environment variable should result in the same configuration as setting it in general_settings.
**Validates: Requirements 9.4**

Property 18: Callback Lifecycle Integration
*For any* LLM call (successful, failed, or streaming), the appropriate callback methods (async_log_success_event, async_log_failure_event, async_log_stream_event) should be invoked with a complete StandardLoggingPayload.
**Validates: Requirements 12.3, 12.4, 12.5, 12.6**

Property 19: Callback Dynamic Disabling Integration
*For any* callback registered in litellm.callbacks, when that callback is in the disabled callbacks list for a request, the callback should not be invoked for that request.
**Validates: Requirements 12.8**

Property 20: Event-Based Notifications
*For any* monitored event (budget threshold breach, rate limit violation, authentication failure), when the event occurs, an email notification should be sent to the configured recipients using the appropriate template.
**Validates: Requirements 13.3, 13.4, 13.5, 13.6**

Property 21: Audit Log Filtering
*For any* audit log query with filter criteria (date range, user, action type), the returned results should include only logs matching all specified criteria.
**Validates: Requirements 14.3**

Property 22: Audit Log Pagination
*For any* audit log query with pagination parameters (page size, page number), the system should return the correct subset of results and include pagination metadata (total count, page count).
**Validates: Requirements 14.4**

Property 23: Audit Log Authorization
*For any* user attempting to access audit logs, the system should only allow access if the user has audit log viewing permissions, and should filter logs to show only logs within the user's scope (tenant/organization).
**Validates: Requirements 14.5**

Property 24: Audit Log Retention
*For any* audit log older than the configured retention period, the system should automatically delete the log during the retention cleanup process.
**Validates: Requirements 14.6**

Property 25: Audit Log Export Formats
*For any* audit log export request, the system should support both CSV and JSON formats, with the exported data containing all log fields in the appropriate format.
**Validates: Requirements 14.7**

Property 26: Premium User Feature Gating
*For any* enterprise-only feature (callback controls, guardrails), when premium_user is False, the feature should be disabled and a warning should be logged when the feature is attempted to be used.
**Validates: Requirements 15.1, 15.2, 15.3, 15.4**

Property 27: Graceful Degradation with Premium Features
*For any* LLM request when premium_user is False, the request should complete successfully using core functionality, with enterprise features gracefully disabled.
**Validates: Requirements 15.5**

Property 28: Vector Store Tenant Isolation
*For any* vector store operation, users should only be able to access vector stores within their tenant, and should not be able to access vector stores from other tenants.
**Validates: Requirements 17.1, 17.2**

Property 29: Vector Store Organization Sharing
*For any* vector store marked as organization-shared, all users within the same organization should be able to access it, while users from other organizations cannot.
**Validates: Requirements 17.3**

Property 30: Vector Store Usage Tracking
*For any* vector store operation (create, query, update, delete), the system should record usage metrics and costs associated with the operation.
**Validates: Requirements 17.4**

Property 31: Cache Backend Flexibility
*For any* managed file or object mapping, the system should work correctly whether using Redis cache or in-memory cache, with consistent behavior across both backends.
**Validates: Requirements 18.6**

## Error Handling

### Error Categories

**1. Integration Errors**
- **Missing Enterprise Module**: When enterprise module is not installed, core should continue without errors
- **Import Failures**: Try/except blocks should catch import errors and log warnings
- **Hook Registration Failures**: Failed hook registration should not crash proxy startup

**2. Authentication and Authorization Errors**
- **Unauthorized File Access**: Return 403 with clear message when user lacks file access
- **Unauthorized Audit Log Access**: Return 403 when user lacks audit log permissions
- **Premium Feature Access**: Log warning and disable feature when premium_user is False

**3. Configuration Errors**
- **Invalid Configuration**: Validate configuration and provide clear error messages
- **Missing Required Settings**: Fail fast with descriptive error for missing required config
- **Environment Variable Errors**: Log warning and use defaults when env vars are invalid

**4. Rate Limiting Errors**
- **Rate Limit Exceeded**: Return 429 with retry-after header and clear message
- **Redis Connection Failure**: Fall back to in-memory rate limiting or disable if not possible

**5. Managed Files Errors**
- **File Not Found**: Return 404 when unified file ID doesn't exist
- **Provider File Missing**: Try other providers in mapping before failing
- **Storage Backend Errors**: Log error and fall back to direct file ID if storage download fails

**6. Guardrail Errors**
- **Secret Detection Failure**: Log error but allow request to proceed (fail open for availability)
- **Guardrail Timeout**: Timeout guardrail checks after configured duration
- **Permission Check Failure**: Default to running guardrails if permission check fails

### Error Handling Patterns

**Fail Open vs Fail Closed**:
- **Fail Open** (prioritize availability):
  - Guardrails (if detection fails, allow request)
  - Callback controls (if parsing fails, run all callbacks)
  - Audit logging (if logging fails, allow request)
  
- **Fail Closed** (prioritize security):
  - Authentication (if auth check fails, deny request)
  - Authorization (if permission check fails, deny access)
  - Rate limiting (if check fails, deny request)

**Graceful Degradation**:
- Enterprise features should degrade gracefully when unavailable
- Core functionality should never be blocked by enterprise feature failures
- Log warnings for degraded functionality but don't fail requests

**Error Response Format**:
```python
{
    "error": {
        "message": "User-friendly error message",
        "type": "error_type",
        "code": "ERROR_CODE",
        "details": {
            # Additional context
        }
    }
}
```

## Testing Strategy

### Dual Testing Approach

The testing strategy combines unit tests for specific scenarios and property-based tests for comprehensive coverage:

**Unit Tests**:
- Specific integration scenarios (hook registration, callback controls)
- Edge cases (empty file lists, missing configuration)
- Error conditions (unauthorized access, rate limit exceeded)
- Mock-based tests for external dependencies (Redis, Prisma, SMTP)

**Property-Based Tests**:
- Hook lifecycle across all request types
- Callback controls with various header/body combinations
- Managed files with different provider combinations
- Secret detection across various input formats
- Authorization checks across all endpoints
- Configuration loading with various settings combinations

### Property Test Configuration

- **Minimum 100 iterations** per property test (due to randomization)
- **Tag format**: `Feature: enterprise-implementation-review, Property {number}: {property_text}`
- Each property test references its design document property number
- Use hypothesis (Python) or fast-check (TypeScript) for property-based testing

### Test Organization

```
tests/enterprise/
├── unit/
│   ├── test_hook_system.py
│   ├── test_callback_controls.py
│   ├── test_managed_files.py
│   ├── test_guardrails.py
│   ├── test_configuration.py
│   └── test_error_handling.py
├── property/
│   ├── test_hook_lifecycle_properties.py
│   ├── test_callback_controls_properties.py
│   ├── test_managed_files_properties.py
│   ├── test_authorization_properties.py
│   └── test_configuration_properties.py
├── integration/
│   ├── test_end_to_end_flow.py
│   ├── test_multi_tenant_isolation.py
│   └── test_backward_compatibility.py
└── fixtures/
    ├── sample_configs.py
    ├── sample_files.py
    └── sample_requests.py
```

### Critical Test Scenarios

**1. Hook System Integration**:
- Verify hooks are called in correct order
- Verify hooks have access to model/deployment info
- Verify hooks can transform requests/responses
- Verify hooks can abort requests with exceptions

**2. Callback Controls**:
- Verify header parsing with various formats
- Verify request body parsing
- Verify premium user checks
- Verify callback identification (string and class)
- Verify logging when callbacks are disabled

**3. Managed Files**:
- Verify unified ID generation and parsing
- Verify model mappings storage and retrieval
- Verify dual storage (cache and database)
- Verify access control
- Verify CRUD operations
- Verify storage backend integration

**4. Guardrails**:
- Verify secret detection across 100+ types
- Verify redaction with [REDACTED]
- Verify permission-based disabling
- Verify logging of detected secrets

**5. Configuration**:
- Verify loading from general_settings
- Verify environment variable support
- Verify validation and error messages
- Verify integration with proxy startup

**6. Backward Compatibility**:
- Verify core functionality without enterprise module
- Verify graceful degradation
- Verify no errors when enterprise features are unavailable

### Mock Strategy

**External Dependencies to Mock**:
- **Prisma Client**: Mock database operations
- **Redis Client**: Mock cache operations
- **SMTP Server**: Mock email sending
- **LLM Providers**: Mock provider API calls
- **Storage Backends**: Mock S3/GCS operations

**Mock Patterns**:
```python
@pytest.fixture
def mock_prisma_client():
    """Mock Prisma client for database operations."""
    client = MagicMock()
    client.db.litellm_managedfiletable.create = AsyncMock()
    client.db.litellm_managedfiletable.find_first = AsyncMock()
    return client

@pytest.fixture
def mock_redis_client():
    """Mock Redis client for cache operations."""
    client = MagicMock()
    client.get = AsyncMock()
    client.set = AsyncMock()
    return client
```

### Performance Testing

**Load Testing Scenarios**:
- 1000 concurrent requests with hooks enabled
- 10000 managed files in database
- 1000 audit log queries per second
- Rate limiting with high request volume

**Performance Targets**:
- Hook overhead: < 10ms per request
- Managed file lookup: < 50ms
- Audit log query: < 100ms
- Rate limit check: < 5ms

### Integration Testing

**End-to-End Scenarios**:
1. Multi-tenant request flow (auth → rate limit → LLM call → cost tracking → audit log)
2. File upload → unified ID creation → LLM call with file → file retrieval
3. Secret detection → redaction → LLM call → response logging
4. Budget threshold breach → email notification
5. Rate limit exceeded → 429 response → retry after delay

**Integration Test Environment**:
- Real Prisma database (test database)
- Real Redis instance (test instance)
- Mock LLM providers (to avoid costs)
- Mock SMTP server (to avoid sending real emails)

## Migration Strategy

### Phase 1: Analysis and Planning (Week 1)

**Objectives**:
- Complete feature comparison matrix
- Identify breaking changes
- Create detailed migration plan
- Set up test environment

**Deliverables**:
- Feature comparison document
- Breaking changes list
- Migration plan with timeline
- Test environment setup

### Phase 2: Hook System Implementation (Week 2-3)

**Objectives**:
- Implement CustomEnterpriseHooks extending CustomLogger
- Migrate middleware logic to hooks
- Implement try/except imports in LiteLLM core
- Test hook lifecycle

**Tasks**:
1. Create CustomEnterpriseHooks class
2. Implement async_pre_call_hook
3. Implement async_post_call_success_hook
4. Implement async_filter_deployments
5. Implement async_pre_call_deployment_hook
6. Add try/except imports to LiteLLM core
7. Register hooks in litellm.callbacks
8. Write unit and property tests
9. Test with real LLM calls

**Validation**:
- All hook methods are called in correct order
- Hooks have access to model/deployment info
- Tenant context is extracted correctly
- Rate limiting works via hooks
- Cost tracking works via hooks

### Phase 3: Callback Controls and Guardrails (Week 4)

**Objectives**:
- Implement callback controls
- Implement secret detection guardrail
- Implement Llama Guard integration
- Implement LLM Guard integration

**Tasks**:
1. Create CustomCallbackControls class
2. Implement header parsing
3. Implement request body parsing
4. Implement premium user checks
5. Create CustomSecretDetection class
6. Implement secret scanning
7. Implement redaction logic
8. Create CustomLlamaGuard class
9. Create CustomLLMGuard class
10. Write unit and property tests

**Validation**:
- Callbacks can be disabled via headers
- Callbacks can be disabled via request body
- Premium user checks work correctly
- Secrets are detected and redacted
- Guardrails can be disabled per user

### Phase 4: Managed Files System (Week 5-6)

**Objectives**:
- Implement managed files system
- Implement unified file IDs
- Implement model mappings
- Implement storage backend integration

**Tasks**:
1. Create managed files hook class
2. Implement unified file ID generation
3. Implement model mappings storage
4. Implement dual storage (cache + database)
5. Implement file operations (CRUD)
6. Implement access control
7. Implement storage backend integration
8. Implement base64 conversion for Vertex AI
9. Write unit and property tests

**Validation**:
- Unified file IDs work correctly
- Model mappings are stored and retrieved
- Files are in both cache and database
- Access control works correctly
- Storage backend files work with Vertex AI

### Phase 5: Configuration and Router Aggregation (Week 7)

**Objectives**:
- Implement EnterpriseProxyConfig
- Refactor router registration
- Align database schema
- Update endpoint paths

**Tasks**:
1. Create CustomEnterpriseProxyConfig class
2. Implement load_enterprise_config method
3. Integrate with proxy_server.py
4. Create custom_enterprise_routes.py
5. Aggregate all routers
6. Update endpoint paths (remove /custom prefix where appropriate)
7. Align database schema with main schema.prisma
8. Write migration scripts

**Validation**:
- Configuration loads from general_settings
- Single router is exported
- Endpoints follow correct patterns
- Database schema is aligned
- Migrations work correctly

### Phase 6: Testing and Documentation (Week 8)

**Objectives**:
- Complete test coverage
- Write migration documentation
- Write integration guide
- Perform load testing

**Tasks**:
1. Write remaining unit tests
2. Write remaining property tests
3. Write integration tests
4. Perform load testing
5. Write migration guide
6. Write integration documentation
7. Write API documentation
8. Create code examples

**Validation**:
- Test coverage > 80%
- All property tests pass
- Load tests meet performance targets
- Documentation is complete and accurate

### Phase 7: Deployment and Monitoring (Week 9)

**Objectives**:
- Deploy to staging environment
- Monitor for issues
- Fix any bugs
- Deploy to production

**Tasks**:
1. Deploy to staging
2. Run smoke tests
3. Monitor logs and metrics
4. Fix any issues
5. Deploy to production
6. Monitor production
7. Create rollback plan

**Validation**:
- All tests pass in staging
- No errors in logs
- Performance meets targets
- Production deployment successful

### Rollback Procedures

**If Issues Occur**:
1. **Immediate Rollback**: Revert to previous version if critical issues
2. **Disable Enterprise Features**: Set premium_user = False to disable enterprise features
3. **Remove Enterprise Module**: Uninstall enterprise module to use core only
4. **Database Rollback**: Run migration rollback scripts if schema changes cause issues

**Rollback Triggers**:
- Critical errors in production
- Performance degradation > 20%
- Data corruption or loss
- Security vulnerabilities discovered

## Implementation Notes

### Key Decisions

**1. Hooks vs Middleware**:
- **Decision**: Use hooks for LLM-level concerns, minimal middleware for HTTP-level concerns
- **Rationale**: Hooks run after routing, have access to model/deployment info, integrate with LiteLLM's callback system
- **Impact**: Requires refactoring middleware logic to hooks

**2. Try/Except Imports**:
- **Decision**: Use try/except imports in LiteLLM core for seamless integration
- **Rationale**: Follows original enterprise pattern, allows optional enterprise module
- **Impact**: Requires changes to LiteLLM core files

**3. Single Router Aggregation**:
- **Decision**: Export single router from custom_enterprise_routes.py
- **Rationale**: Simpler integration, follows original enterprise pattern
- **Impact**: Requires refactoring router registration

**4. Database Schema Alignment**:
- **Decision**: Add enterprise tables to main schema.prisma
- **Rationale**: Avoids schema conflicts, simplifies migrations
- **Impact**: Requires schema migration and coordination with LiteLLM core

**5. Endpoint Path Strategy**:
- **Decision**: Extend existing endpoints where possible, use /audit prefix for new audit endpoints
- **Rationale**: Maintains consistency, avoids parallel systems
- **Impact**: Requires refactoring some endpoints

### Dependencies

**Required Libraries**:
- `detect-secrets`: For secret detection guardrail
- `hypothesis`: For property-based testing (Python)
- `pytest-asyncio`: For async test support
- `fakeredis`: For Redis mocking in tests

**Optional Libraries**:
- `llama-guard`: For Llama Guard integration
- `llm-guard`: For LLM Guard integration
- `boto3`: For AWS S3 storage backend
- `google-cloud-storage`: For GCS storage backend

### Performance Considerations

**Optimization Strategies**:
- Cache managed file mappings in Redis for fast lookup
- Use database indexes on tenant_id, organization_id, user_id
- Batch audit log writes to reduce database load
- Use connection pooling for Prisma and Redis
- Implement rate limiting with sliding window algorithm

**Monitoring Metrics**:
- Hook execution time per request
- Managed file lookup latency
- Audit log write latency
- Rate limit check latency
- Cache hit rate
- Database query performance

### Security Considerations

**Security Measures**:
- Validate all user inputs
- Use parameterized queries to prevent SQL injection
- Implement proper access control checks
- Log all security-relevant events
- Encrypt sensitive data at rest
- Use HTTPS for all API endpoints
- Implement rate limiting to prevent abuse
- Validate file uploads to prevent malicious files

**Compliance Requirements**:
- GDPR: Support data deletion and export
- SOC 2: Implement audit logging and access controls
- HIPAA: Encrypt sensitive data, implement access controls
- PCI DSS: Protect payment-related data

## Conclusion

This design provides a comprehensive plan for aligning the custom enterprise implementation with LiteLLM's architecture. The key improvements are:

1. **Hook System**: Replace middleware with CustomLogger-based hooks for proper lifecycle integration
2. **Callback Controls**: Implement dynamic callback disabling for observability flexibility
3. **Managed Files**: Implement unified file ID system for multi-provider file operations
4. **Guardrails**: Implement secret detection and content moderation for security
5. **Configuration**: Align with EnterpriseProxyConfig pattern for consistent configuration
6. **Router Aggregation**: Use single router export for simpler integration
7. **Database Schema**: Align with main schema.prisma to avoid conflicts
8. **Endpoint Strategy**: Extend existing endpoints rather than creating parallel systems

The migration strategy provides a phased approach over 9 weeks, with clear objectives, tasks, and validation criteria for each phase. The testing strategy ensures comprehensive coverage through unit tests, property-based tests, and integration tests.

By following this design, the custom enterprise implementation will properly integrate with LiteLLM's architecture, provide all critical enterprise features, and maintain backward compatibility with non-enterprise deployments.
