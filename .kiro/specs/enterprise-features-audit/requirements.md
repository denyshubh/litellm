# Enterprise Features Audit - Requirements

## Overview
This spec documents all enterprise (non-open source licensed) features in the LiteLLM repository, their locations, and where they are being used throughout the codebase.

## User Stories

### 1. Identify All Enterprise Features
As a developer or compliance officer, I need to understand what features are licensed under the BerriAI Enterprise License so I can:
- Ensure proper licensing compliance
- Understand which features require a commercial license
- Identify which code paths are enterprise-only
- Make informed decisions about feature usage

### 2. Map Enterprise Feature Usage
As a developer, I need to know where enterprise features are being used in the codebase so I can:
- Understand dependencies between open-source and enterprise code
- Identify integration points
- Understand how enterprise features are conditionally loaded
- Maintain proper separation of concerns

### 3. Document Enterprise Feature Dependencies
As a maintainer, I need to understand how enterprise features are imported and used so I can:
- Ensure graceful degradation when enterprise code is not available
- Maintain backward compatibility
- Understand error handling for missing enterprise features
- Plan for future enterprise feature development

## Acceptance Criteria

### 1. Enterprise Features Identified
- [ ] All enterprise directories and modules are catalogued
- [ ] Each enterprise feature is clearly named and described
- [ ] Feature categories are organized logically
- [ ] Enterprise license requirements are documented

### 2. Usage Locations Mapped
- [ ] All imports of enterprise modules are identified
- [ ] All conditional checks for enterprise features are found
- [ ] All premium_user checks are documented
- [ ] Integration points between open-source and enterprise code are identified

### 3. Feature Documentation Complete
- [ ] Each enterprise feature has a description of what it does
- [ ] The location of each feature in the codebase is documented
- [ ] Where each feature is used is clearly indicated
- [ ] The type of integration (conditional import, premium check, etc.) is noted

### 4. Comprehensive Reference Document
- [ ] A complete mapping document is created showing:
  - Enterprise feature name and location
  - What the feature does
  - Where it's used in the codebase
  - How it's integrated (conditional import, premium check, etc.)
  - Any dependencies or related features

## Key Enterprise Features to Document

### Proxy Server Features
- Audit logging
- SCIM v2 endpoints
- SSO (Single Sign-On) with Microsoft/Google/Generic providers
- Custom branding (DOCS_TITLE, DOCS_DESCRIPTION)
- Managed files handling
- Batch cost checking
- Responses cost checking
- Custom authentication settings

### Callback & Integration Features
- PagerDuty alerting
- Email notifications (Resend, SendGrid, SMTP)
- Secret detection
- LLM Guard integration
- Llama Guard integration
- Custom guardrail integration
- Callback controls (dynamic callback disabling)

### Key Management Features
- Enterprise key management parameters
- Temporary budget increases
- Enforced parameters for keys
- Tag-based routing and spend tracking
- Model access groups
- Object permissions (vector stores, agents, agent access groups)

### Team Management Features
- Team admin assignment
- Tag-based team organization
- Team member management

### Authentication & Authorization
- Custom SSO handlers
- Enterprise route checks
- User API key authentication enhancements

### Utility Features
- Enterprise logging enhancements
- Enterprise core utilities
- Enterprise type definitions

## Related Files
- `enterprise/LICENSE.md` - Enterprise license terms
- `enterprise/README.md` - Enterprise features overview
- `litellm/proxy/auth/litellm_license.py` - License checking logic
- `litellm/proxy/proxy_server.py` - Main proxy server with premium_user checks
