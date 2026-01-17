-- =============================================================================
-- LiteLLM Custom Enterprise - Rollback Migration 001
-- =============================================================================
-- Rollback: 001_initial_enterprise_schema
-- Description: Removes enterprise-specific tables created by migration 001
-- Requirements: 21.6 - Support rollback of schema changes
-- =============================================================================

-- WARNING: This rollback will DELETE ALL DATA in the enterprise tables!
-- Make sure to backup any important data before running this rollback.

-- =============================================================================
-- Drop Indexes First (for tables that will be dropped)
-- =============================================================================

-- LiteLLM_EnterpriseOrgSettings indexes
DROP INDEX IF EXISTS "LiteLLM_EnterpriseOrgSettings_organization_id_idx";
DROP INDEX IF EXISTS "LiteLLM_EnterpriseOrgSettings_organization_id_key";

-- LiteLLM_ADGroupMapping indexes
DROP INDEX IF EXISTS "LiteLLM_ADGroupMapping_organization_id_idx";
DROP INDEX IF EXISTS "LiteLLM_ADGroupMapping_organization_id_ad_group_id_key";

-- LiteLLM_RateLimitConfig indexes
DROP INDEX IF EXISTS "LiteLLM_RateLimitConfig_entity_type_entity_id_idx";
DROP INDEX IF EXISTS "LiteLLM_RateLimitConfig_entity_type_entity_id_key";

-- LiteLLM_SecretMetadata indexes
DROP INDEX IF EXISTS "LiteLLM_SecretMetadata_organization_id_idx";
DROP INDEX IF EXISTS "LiteLLM_SecretMetadata_organization_id_secret_name_key";

-- LiteLLM_EnterpriseAuditLog indexes
DROP INDEX IF EXISTS "LiteLLM_EnterpriseAuditLog_organization_id_idx";
DROP INDEX IF EXISTS "LiteLLM_EnterpriseAuditLog_actor_id_idx";
DROP INDEX IF EXISTS "LiteLLM_EnterpriseAuditLog_timestamp_idx";
DROP INDEX IF EXISTS "LiteLLM_EnterpriseAuditLog_action_idx";

-- =============================================================================
-- Drop Tables
-- =============================================================================

-- Drop enterprise tables in reverse dependency order
DROP TABLE IF EXISTS "LiteLLM_EnterpriseAuditLog";
DROP TABLE IF EXISTS "LiteLLM_SecretMetadata";
DROP TABLE IF EXISTS "LiteLLM_RateLimitConfig";
DROP TABLE IF EXISTS "LiteLLM_ADGroupMapping";
DROP TABLE IF EXISTS "LiteLLM_EnterpriseOrgSettings";

-- =============================================================================
-- Remove Migration Record
-- =============================================================================

DELETE FROM "_LiteLLM_EnterpriseMigrations" 
WHERE "migration_name" = '001_initial_enterprise_schema';

-- Note: We do NOT drop the _LiteLLM_EnterpriseMigrations table itself
-- as it may contain records for other migrations

-- =============================================================================
-- End of Rollback
-- =============================================================================
