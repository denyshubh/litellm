# Enterprise Features Audit - Specification

This specification documents all enterprise (non-open source licensed) features in the LiteLLM repository, their locations, and where they are being used throughout the codebase.

## Documents in This Spec

### 1. **requirements.md**
User stories and acceptance criteria for the enterprise features audit. Defines what needs to be documented and why.

### 2. **design.md**
Comprehensive design document covering:
- Enterprise code organization and architecture
- Integration patterns used throughout the codebase
- Detailed catalog of all 30 enterprise features
- License validation process
- Error handling and security considerations
- Deployment considerations

### 3. **tasks.md**
Implementation task list with 12 major tasks covering:
- Creating reference documents
- Mapping enterprise feature usage
- Documenting hooks and callbacks
- Documenting authentication and key management
- Creating compliance documentation
- Generating summary documents

### 4. **ENTERPRISE_FEATURES_MAPPING.md** ⭐ (Main Reference)
Complete mapping of all enterprise features including:
- Quick reference table (30 features)
- Detailed documentation for each feature
- Location in codebase
- Premium requirements
- Integration patterns
- Configuration details
- Error messages
- Security and deployment considerations

### 5. **QUICK_REFERENCE.md**
Quick reference guide for developers including:
- Directory structure
- Feature categories
- Key integration points
- Premium user check locations
- Environment variables
- Configuration examples
- Common error messages
- How to enable enterprise features
- Troubleshooting guide

## Key Findings

### Enterprise Features Count: 30

**By Category:**
- Proxy Server Features: 4
- Authentication & Authorization: 4
- Key Management: 6
- Team Management: 2
- Callbacks & Integration: 7
- Cost Management: 2
- Enterprise Hooks: 3
- Logging & Utilities: 2

### Integration Points: 50+

Enterprise features are integrated into the open-source codebase through:
- Conditional imports (try-except blocks)
- Premium user checks (premium_user flag)
- Dependency injection
- Factory patterns
- Configuration-based activation

### License Validation

All enterprise features are gated by:
1. `LITELLM_LICENSE` environment variable
2. Cryptographic license validation
3. Global `premium_user` flag in `litellm/proxy/proxy_server.py`

### Graceful Degradation

All enterprise features use try-except blocks to ensure:
- Open-source deployments work without enterprise code
- No hard dependencies on enterprise modules
- Proxy server starts even if enterprise code is missing
- Features fail gracefully when not available

## Enterprise Feature Highlights

### Most Integrated Features
1. **Email Notifications** - Used in 4+ locations
2. **Dynamic Callback Disabling** - Used in logging system
3. **Enterprise Key Management** - Used in key creation flow
4. **SSO** - Used in authentication flow

### Most Restricted Features
1. **SCIM v2** - Requires premium license
2. **Team Admin Assignment** - Requires premium license
3. **Audit Logging** - Requires premium license
4. **Custom Branding** - Requires premium license

### Most Complex Features
1. **Email Notification System** - 4 implementations (Resend, SendGrid, SMTP, Base)
2. **Content Moderation** - 4 hook implementations
3. **SSO** - 3 provider implementations (Microsoft, Google, Generic OIDC)
4. **Enterprise Key Management** - Multiple parameters and validations

## Directory Structure

```
enterprise/
├── LICENSE.md                          # BerriAI Enterprise License
├── README.md                           # Enterprise overview
├── enterprise_hooks/                   # 5 enterprise hooks
├── enterprise_ui/                      # UI customizations
├── litellm_enterprise/                 # Main enterprise module
│   ├── enterprise_callbacks/           # 6+ callback implementations
│   ├── integrations/                   # Custom guardrails
│   ├── litellm_core_utils/             # Enhanced logging
│   ├── proxy/                          # Proxy features
│   │   ├── auth/                       # 3 auth enhancements
│   │   ├── common_utils/               # 2 cost checking modules
│   │   ├── hooks/                      # File management
│   │   ├── management_endpoints/       # Management endpoints
│   │   ├── vector_stores/              # Vector store management
│   │   ├── audit_logging_endpoints.py
│   │   ├── enterprise_routes.py
│   │   ├── proxy_server.py
│   │   └── utils.py
│   └── types/                          # Type definitions
└── cloudformation_stack/               # AWS CloudFormation
```

## Key Integration Points

### In litellm/proxy/proxy_server.py
- Line 538: Premium user flag initialization
- Line 573-582: Custom branding
- Line 2642-2649: Enforced parameters validation
- Line 4715-4718: Batch cost checking
- Line 4746-4749: Responses cost checking

### In litellm/proxy/management_endpoints/
- team_endpoints.py: Team admin assignment, audit logging
- key_management_endpoints.py: Enterprise key parameters
- ui_sso.py: SSO implementation
- scim/scim_v2.py: SCIM v2 endpoints

### In litellm/litellm_core_utils/
- litellm_logging.py: Enterprise callbacks
- custom_logger_registry.py: PagerDuty, email callbacks

### In litellm/proxy/hooks/
- __init__.py: Enterprise hooks registration
- key_management_event_hooks.py: Email notifications
- user_management_event_hooks.py: Email notifications

## How to Use This Specification

### For Compliance Officers
1. Read **ENTERPRISE_FEATURES_MAPPING.md** for complete feature list
2. Review **design.md** for security considerations
3. Check **QUICK_REFERENCE.md** for license validation process

### For Developers
1. Start with **QUICK_REFERENCE.md** for quick lookup
2. Refer to **ENTERPRISE_FEATURES_MAPPING.md** for detailed information
3. Check **design.md** for integration patterns

### For DevOps/Infrastructure
1. Review **QUICK_REFERENCE.md** for environment variables
2. Check **design.md** for deployment considerations
3. Refer to **ENTERPRISE_FEATURES_MAPPING.md** for configuration details

### For Maintainers
1. Read **design.md** for architecture overview
2. Review **tasks.md** for documentation tasks
3. Use **ENTERPRISE_FEATURES_MAPPING.md** as reference

## License Information

All enterprise features are licensed under the **BerriAI Enterprise License**.

- **License File**: `enterprise/LICENSE.md`
- **License Terms**: Requires valid `LITELLM_LICENSE` environment variable
- **Trial**: 7-day trial available at https://www.litellm.ai/#trial
- **Pricing**: https://www.litellm.ai/#pricing
- **Contact**: https://calendly.com/d/4mp-gd3-k5k/litellm-1-1-onboarding-chat

## Key Statistics

| Metric | Count |
|--------|-------|
| Total Enterprise Features | 30 |
| Enterprise Directories | 5 |
| Enterprise Modules | 15+ |
| Integration Points | 50+ |
| Premium User Checks | 20+ |
| Conditional Imports | 30+ |
| Email Implementations | 4 |
| Moderation Hooks | 4 |
| SSO Providers | 3 |

## Related Documentation

- **Official Enterprise Docs**: https://docs.litellm.ai/docs/proxy/enterprise
- **Enterprise README**: `enterprise/README.md`
- **Enterprise LICENSE**: `enterprise/LICENSE.md`
- **License Checking**: `litellm/proxy/auth/litellm_license.py`

## Next Steps

To implement the tasks in this specification:

1. **Start with Task 1**: Create comprehensive CSV/JSON mapping
2. **Continue with Task 2**: Map enterprise feature usage
3. **Complete remaining tasks**: Document all features systematically

Each task builds on previous ones to create a complete audit trail of enterprise features.

## Questions?

For questions about this specification:
- Review the **design.md** for architectural details
- Check **ENTERPRISE_FEATURES_MAPPING.md** for specific features
- Refer to **QUICK_REFERENCE.md** for quick answers
- Contact LiteLLM team for licensing questions

---

**Specification Created**: January 16, 2026  
**Status**: Complete - Ready for Implementation  
**Version**: 1.0
