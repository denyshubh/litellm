-- =============================================================================
-- LiteLLM Custom Enterprise - Initial Schema Migration
-- =============================================================================
-- Migration: 001_initial_enterprise_schema
-- Description: Creates enterprise-specific tables for multi-tenant features
-- Requirements: 21.1, 21.2, 21.3, 21.4, 21.5
-- =============================================================================

-- This migration is idempotent - it can be run multiple times safely
-- All CREATE TABLE statements use IF NOT EXISTS
-- All CREATE INDEX statements use IF NOT EXISTS

-- =============================================================================
-- Table: LiteLLM_EnterpriseOrgSettings
-- =============================================================================
-- Stores per-organization configuration for enterprise features including
-- Microsoft Entra ID SSO settings, AD group mappings, secret manager
-- configuration, and rate limit settings.
-- =============================================================================

CREATE TABLE IF NOT EXISTS "LiteLLM_EnterpriseOrgSettings" (
    -- Primary key - UUID for unique identification
    "id" TEXT NOT NULL,
    
    -- Foreign key reference to LiteLLM_OrganizationTable.organization_id
    -- Each organization can have at most one enterprise settings record
    "organization_id" TEXT NOT NULL,
    
    -- Microsoft Entra ID (Azure AD) SSO Configuration
    "entra_tenant_id" TEXT,
    "entra_client_id" TEXT,
    
    -- AD Group to Role/Team Mappings (JSON format)
    "ad_group_mappings" JSONB NOT NULL DEFAULT '{}',
    
    -- Default team ID for new users who don't match any AD group mapping
    "default_team_id" TEXT,
    
    -- External Secret Manager Configuration
    "secret_manager_type" TEXT,
    "secret_manager_config" JSONB NOT NULL DEFAULT '{}',
    
    -- Organization-level rate limit configuration (JSON format)
    "rate_limit_config" JSONB NOT NULL DEFAULT '{}',
    
    -- Audit timestamps
    "created_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Primary key constraint
    CONSTRAINT "LiteLLM_EnterpriseOrgSettings_pkey" PRIMARY KEY ("id")
);

-- Unique constraint on organization_id
CREATE UNIQUE INDEX IF NOT EXISTS "LiteLLM_EnterpriseOrgSettings_organization_id_key" 
    ON "LiteLLM_EnterpriseOrgSettings"("organization_id");

-- Index for fast lookup by organization_id
CREATE INDEX IF NOT EXISTS "LiteLLM_EnterpriseOrgSettings_organization_id_idx" 
    ON "LiteLLM_EnterpriseOrgSettings"("organization_id");

-- =============================================================================
-- Table: LiteLLM_ADGroupMapping
-- =============================================================================
-- Stores detailed mappings from Azure AD group IDs to internal roles and teams.
-- =============================================================================

CREATE TABLE IF NOT EXISTS "LiteLLM_ADGroupMapping" (
    -- Primary key - UUID for unique identification
    "id" TEXT NOT NULL,
    
    -- Foreign key reference to LiteLLM_OrganizationTable.organization_id
    "organization_id" TEXT NOT NULL,
    
    -- The Azure AD group object ID (GUID format)
    "ad_group_id" TEXT NOT NULL,
    
    -- The internal role to assign to users in this AD group
    -- Valid values: "org_admin", "team_admin", "team_member"
    "role" TEXT,
    
    -- The team ID to assign users to when they belong to this AD group
    "team_id" TEXT,
    
    -- Priority for conflict resolution (higher takes precedence)
    "priority" INTEGER NOT NULL DEFAULT 0,
    
    -- Audit timestamps
    "created_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Primary key constraint
    CONSTRAINT "LiteLLM_ADGroupMapping_pkey" PRIMARY KEY ("id")
);

-- Unique constraint: each AD group can only have one mapping per organization
CREATE UNIQUE INDEX IF NOT EXISTS "LiteLLM_ADGroupMapping_organization_id_ad_group_id_key" 
    ON "LiteLLM_ADGroupMapping"("organization_id", "ad_group_id");

-- Index for fast lookup of all mappings for an organization
CREATE INDEX IF NOT EXISTS "LiteLLM_ADGroupMapping_organization_id_idx" 
    ON "LiteLLM_ADGroupMapping"("organization_id");

-- =============================================================================
-- Table: LiteLLM_RateLimitConfig
-- =============================================================================
-- Stores rate limit configurations for various entity types.
-- =============================================================================

CREATE TABLE IF NOT EXISTS "LiteLLM_RateLimitConfig" (
    -- Primary key - UUID for unique identification
    "id" TEXT NOT NULL,
    
    -- The type of entity this rate limit applies to
    -- Valid values: "organization", "team", "user", "key"
    "entity_type" TEXT NOT NULL,
    
    -- The ID of the entity (polymorphic reference)
    "entity_id" TEXT NOT NULL,
    
    -- Requests per minute limit (null = no limit)
    "rpm_limit" INTEGER,
    
    -- Tokens per minute limit (null = no limit)
    "tpm_limit" INTEGER,
    
    -- Sliding window size in seconds
    "window_seconds" INTEGER NOT NULL DEFAULT 60,
    
    -- Audit timestamps
    "created_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updated_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Primary key constraint
    CONSTRAINT "LiteLLM_RateLimitConfig_pkey" PRIMARY KEY ("id")
);

-- Unique constraint: each entity can only have one rate limit configuration
CREATE UNIQUE INDEX IF NOT EXISTS "LiteLLM_RateLimitConfig_entity_type_entity_id_key" 
    ON "LiteLLM_RateLimitConfig"("entity_type", "entity_id");

-- Composite index for fast lookup by entity type and ID
CREATE INDEX IF NOT EXISTS "LiteLLM_RateLimitConfig_entity_type_entity_id_idx" 
    ON "LiteLLM_RateLimitConfig"("entity_type", "entity_id");

-- =============================================================================
-- Table: LiteLLM_SecretMetadata
-- =============================================================================
-- Stores metadata about secrets managed through external secret managers.
-- Actual secret values are stored in AWS Secrets Manager or HashiCorp Vault.
-- =============================================================================

CREATE TABLE IF NOT EXISTS "LiteLLM_SecretMetadata" (
    -- Primary key - UUID for unique identification
    "id" TEXT NOT NULL,
    
    -- Foreign key reference to LiteLLM_OrganizationTable.organization_id
    "organization_id" TEXT NOT NULL,
    
    -- The name/identifier of the secret in the external secret manager
    "secret_name" TEXT NOT NULL,
    
    -- Classification of the secret type
    -- Valid values: "api_key", "credential", "config"
    "secret_type" TEXT NOT NULL,
    
    -- The LLM provider this secret is associated with (if applicable)
    "provider" TEXT,
    
    -- Human-readable description of the secret's purpose
    "description" TEXT,
    
    -- When the secret expires and should be rotated
    "expires_at" TIMESTAMP(3),
    
    -- When the secret was last rotated
    "last_rotated_at" TIMESTAMP(3),
    
    -- Audit timestamps
    "created_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "created_by" TEXT NOT NULL,
    "updated_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- Primary key constraint
    CONSTRAINT "LiteLLM_SecretMetadata_pkey" PRIMARY KEY ("id")
);

-- Unique constraint: each secret name must be unique within an organization
CREATE UNIQUE INDEX IF NOT EXISTS "LiteLLM_SecretMetadata_organization_id_secret_name_key" 
    ON "LiteLLM_SecretMetadata"("organization_id", "secret_name");

-- Index for fast lookup of all secrets for an organization
CREATE INDEX IF NOT EXISTS "LiteLLM_SecretMetadata_organization_id_idx" 
    ON "LiteLLM_SecretMetadata"("organization_id");

-- =============================================================================
-- Table: LiteLLM_EnterpriseAuditLog
-- =============================================================================
-- Extended audit log with enterprise-specific fields for comprehensive
-- security auditing and compliance.
-- =============================================================================

CREATE TABLE IF NOT EXISTS "LiteLLM_EnterpriseAuditLog" (
    -- Primary key - UUID for unique identification
    "id" TEXT NOT NULL,
    
    -- When the audited action occurred
    "timestamp" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    
    -- The type of action that was performed
    "action" TEXT NOT NULL,
    
    -- The ID of the actor who performed the action
    "actor_id" TEXT NOT NULL,
    
    -- The type of actor: "user", "system", "api_key"
    "actor_type" TEXT NOT NULL,
    
    -- The type of resource that was affected
    "resource_type" TEXT NOT NULL,
    
    -- The ID of the affected resource
    "resource_id" TEXT NOT NULL,
    
    -- Multi-tenant context
    "organization_id" TEXT,
    "team_id" TEXT,
    
    -- Request metadata for security investigation
    "ip_address" TEXT,
    "user_agent" TEXT,
    
    -- Change tracking for update actions (JSON format)
    "before_value" JSONB,
    "after_value" JSONB,
    
    -- Additional metadata for extensibility (JSON format)
    "metadata" JSONB NOT NULL DEFAULT '{}',
    
    -- Primary key constraint
    CONSTRAINT "LiteLLM_EnterpriseAuditLog_pkey" PRIMARY KEY ("id")
);

-- Index for filtering audit logs by organization
CREATE INDEX IF NOT EXISTS "LiteLLM_EnterpriseAuditLog_organization_id_idx" 
    ON "LiteLLM_EnterpriseAuditLog"("organization_id");

-- Index for filtering audit logs by actor
CREATE INDEX IF NOT EXISTS "LiteLLM_EnterpriseAuditLog_actor_id_idx" 
    ON "LiteLLM_EnterpriseAuditLog"("actor_id");

-- Index for filtering audit logs by timestamp
CREATE INDEX IF NOT EXISTS "LiteLLM_EnterpriseAuditLog_timestamp_idx" 
    ON "LiteLLM_EnterpriseAuditLog"("timestamp");

-- Index for filtering audit logs by action type
CREATE INDEX IF NOT EXISTS "LiteLLM_EnterpriseAuditLog_action_idx" 
    ON "LiteLLM_EnterpriseAuditLog"("action");

-- =============================================================================
-- Migration Tracking Table
-- =============================================================================
-- Tracks which migrations have been applied to support idempotent execution.
-- =============================================================================

CREATE TABLE IF NOT EXISTS "_LiteLLM_EnterpriseMigrations" (
    "id" TEXT NOT NULL,
    "migration_name" TEXT NOT NULL,
    "applied_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "checksum" TEXT,
    
    CONSTRAINT "_LiteLLM_EnterpriseMigrations_pkey" PRIMARY KEY ("id")
);

CREATE UNIQUE INDEX IF NOT EXISTS "_LiteLLM_EnterpriseMigrations_migration_name_key" 
    ON "_LiteLLM_EnterpriseMigrations"("migration_name");

-- Record this migration as applied (idempotent insert)
INSERT INTO "_LiteLLM_EnterpriseMigrations" ("id", "migration_name", "checksum")
SELECT 
    '001_initial_enterprise_schema',
    '001_initial_enterprise_schema',
    'v1.0.0'
WHERE NOT EXISTS (
    SELECT 1 FROM "_LiteLLM_EnterpriseMigrations" 
    WHERE "migration_name" = '001_initial_enterprise_schema'
);

-- =============================================================================
-- End of Migration
-- =============================================================================
