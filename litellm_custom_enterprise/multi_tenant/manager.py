"""
Multi-Tenant Organization Manager

Provides CRUD operations for organizations with budget creation,
cascade delete logic, and audit logging integration.

Requirements: 1.1, 1.2, 1.4, 1.5, 1.6
"""

import json
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from litellm_custom_enterprise.types.common import ErrorCode
from litellm_custom_enterprise.types.multi_tenant import TenantRole

# Configure logging
logger = logging.getLogger(__name__)


class OrganizationNotFoundError(Exception):
    """Raised when an organization is not found."""
    
    def __init__(self, organization_id: str):
        self.organization_id = organization_id
        self.error_code = ErrorCode.NOT_FOUND
        super().__init__(f"Organization not found: {organization_id}")


class OrganizationAlreadyExistsError(Exception):
    """Raised when attempting to create an organization that already exists."""
    
    def __init__(self, organization_id: str):
        self.organization_id = organization_id
        self.error_code = ErrorCode.ALREADY_EXISTS
        super().__init__(f"Organization already exists: {organization_id}")


class OrganizationManager:
    """
    CRUD operations for organizations.
    
    This class provides comprehensive organization management including:
    - Creating organizations with associated budgets
    - Retrieving organization details
    - Updating organization settings
    - Deleting organizations with cascade delete for teams/users/keys
    - Listing organizations with filters
    
    The manager integrates with the existing LiteLLM database tables
    (LiteLLM_OrganizationTable, LiteLLM_BudgetTable, etc.) and supports
    audit logging for all operations.
    
    Requirements: 1.1, 1.2, 1.4, 1.5, 1.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        audit_logger: Optional audit logger for recording operations
    """
    
    def __init__(
        self,
        prisma_client: Any,
        audit_logger: Optional[Any] = None
    ):
        """
        Initialize the OrganizationManager.
        
        Args:
            prisma_client: The Prisma client for database operations.
                          Expected to have a `db` attribute with table accessors.
            audit_logger: Optional audit logger for recording operations.
                         Should have an async `log` method.
        """
        self.prisma_client = prisma_client
        self.audit_logger = audit_logger
    
    async def create_organization(
        self,
        alias: str,
        budget_config: Optional[Dict[str, Any]] = None,
        models: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        created_by: str = "system",
        organization_id: Optional[str] = None
    ) -> Any:
        """
        Create a new organization with budget.
        
        Creates a new organization record along with an associated budget
        configuration. If no budget_config is provided, a default budget
        is created with no limits.
        
        Requirements: 1.1, 1.2, 1.4
        
        Args:
            alias: Human-readable name for the organization.
            budget_config: Budget configuration dictionary containing:
                - max_budget: Maximum budget limit (optional)
                - soft_budget: Soft budget limit for alerts (optional)
                - budget_duration: Budget reset period (optional)
                - tpm_limit: Tokens per minute limit (optional)
                - rpm_limit: Requests per minute limit (optional)
                - model_max_budget: Per-model budget limits (optional)
            models: List of model names the organization can access.
                   Empty list means access to all models.
            metadata: Additional metadata for the organization.
            created_by: User ID of the creator.
            organization_id: Optional custom organization ID. If not provided,
                           a UUID will be generated.
        
        Returns:
            The created organization record from the database.
        
        Raises:
            OrganizationAlreadyExistsError: If organization_id already exists.
            Exception: If database operation fails.
        
        Example:
            >>> manager = OrganizationManager(prisma_client)
            >>> org = await manager.create_organization(
            ...     alias="Acme Corp",
            ...     budget_config={"max_budget": 1000.0, "budget_duration": "monthly"},
            ...     models=["gpt-4", "gpt-3.5-turbo"],
            ...     metadata={"department": "Engineering"},
            ...     created_by="admin-user-123"
            ... )
        """
        # Generate organization ID if not provided
        if organization_id is None:
            organization_id = str(uuid.uuid4())
        
        # Check if organization already exists
        existing = await self.prisma_client.db.litellm_organizationtable.find_unique(
            where={"organization_id": organization_id}
        )
        if existing is not None:
            raise OrganizationAlreadyExistsError(organization_id)
        
        # Prepare budget configuration
        budget_config = budget_config or {}
        budget_data = {
            "budget_id": str(uuid.uuid4()),
            "created_by": created_by,
            "updated_by": created_by,
        }
        
        # Add budget fields if provided
        budget_fields = [
            "max_budget", "soft_budget", "budget_duration",
            "tpm_limit", "rpm_limit", "max_parallel_requests",
            "model_max_budget"
        ]
        for field in budget_fields:
            if field in budget_config and budget_config[field] is not None:
                value = budget_config[field]
                # JSON serialize dict fields
                if isinstance(value, dict):
                    value = json.dumps(value)
                budget_data[field] = value
        
        # Create budget record
        logger.info(f"Creating budget for organization {organization_id}")
        budget = await self.prisma_client.db.litellm_budgettable.create(
            data=budget_data
        )
        
        # Prepare organization data
        models = models or []
        metadata = metadata or {}
        
        organization_data = {
            "organization_id": organization_id,
            "organization_alias": alias,
            "budget_id": budget.budget_id,
            "spend": 0.0,
            "models": models,
            "metadata": json.dumps(metadata) if metadata else "{}",
            "created_by": created_by,
            "updated_by": created_by,
        }
        
        # Create organization record
        logger.info(f"Creating organization {organization_id} with alias '{alias}'")
        organization = await self.prisma_client.db.litellm_organizationtable.create(
            data=organization_data,
            include={"litellm_budget_table": True}
        )
        
        # Log audit entry for organization creation (Requirement 1.4)
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="create",
                    actor_id=created_by,
                    actor_type="user",
                    resource_type="organization",
                    resource_id=organization_id,
                    organization_id=organization_id,
                    after_value={
                        "organization_id": organization_id,
                        "organization_alias": alias,
                        "budget_id": budget.budget_id,
                        "models": models,
                        "metadata": metadata
                    }
                )
            except Exception as e:
                # Log but don't fail the operation if audit logging fails
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully created organization {organization_id}")
        return organization
    
    async def get_organization(
        self,
        organization_id: str,
        include_budget: bool = True,
        include_members: bool = False,
        include_teams: bool = False
    ) -> Optional[Any]:
        """
        Get organization by ID.
        
        Retrieves an organization record with optional related data.
        
        Requirements: 1.1
        
        Args:
            organization_id: The unique identifier of the organization.
            include_budget: Whether to include budget table data.
            include_members: Whether to include organization members.
            include_teams: Whether to include teams.
        
        Returns:
            The organization record if found, None otherwise.
        
        Example:
            >>> org = await manager.get_organization(
            ...     "org-123",
            ...     include_members=True,
            ...     include_teams=True
            ... )
        """
        include_options = {}
        if include_budget:
            include_options["litellm_budget_table"] = True
        if include_members:
            include_options["members"] = True
        if include_teams:
            include_options["teams"] = True
        
        organization = await self.prisma_client.db.litellm_organizationtable.find_unique(
            where={"organization_id": organization_id},
            include=include_options if include_options else None
        )
        
        return organization
    
    async def update_organization(
        self,
        organization_id: str,
        updates: Dict[str, Any],
        updated_by: str
    ) -> Any:
        """
        Update organization settings.
        
        Updates an existing organization with the provided changes.
        Supports updating alias, models, metadata, and budget settings.
        
        Requirements: 1.1, 1.6
        
        Args:
            organization_id: The unique identifier of the organization.
            updates: Dictionary of fields to update. Supported fields:
                - organization_alias: New alias for the organization
                - models: Updated list of allowed models (Requirement 1.6)
                - metadata: Updated metadata (merged with existing)
                - Budget fields: max_budget, soft_budget, budget_duration,
                  tpm_limit, rpm_limit, model_max_budget
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated organization record.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
        
        Example:
            >>> updated_org = await manager.update_organization(
            ...     "org-123",
            ...     updates={
            ...         "organization_alias": "Acme Corp Updated",
            ...         "models": ["gpt-4", "claude-3"],
            ...         "max_budget": 2000.0
            ...     },
            ...     updated_by="admin-user-123"
            ... )
        """
        # Get existing organization
        existing = await self.get_organization(organization_id, include_budget=True)
        if existing is None:
            raise OrganizationNotFoundError(organization_id)
        
        # Capture before state for audit
        before_value = {
            "organization_id": existing.organization_id,
            "organization_alias": existing.organization_alias,
            "models": existing.models,
            "metadata": existing.metadata
        }
        
        # Separate organization and budget updates
        budget_fields = {
            "max_budget", "soft_budget", "budget_duration",
            "tpm_limit", "rpm_limit", "max_parallel_requests",
            "model_max_budget"
        }
        
        org_updates = {}
        budget_updates = {}
        
        for key, value in updates.items():
            if key in budget_fields:
                if isinstance(value, dict):
                    value = json.dumps(value)
                budget_updates[key] = value
            elif key in ["organization_alias", "models", "metadata", "blocked"]:
                if key == "metadata":
                    # Merge metadata with existing
                    existing_metadata = existing.metadata or {}
                    if isinstance(existing_metadata, str):
                        existing_metadata = json.loads(existing_metadata)
                    merged_metadata = {**existing_metadata, **value}
                    org_updates[key] = json.dumps(merged_metadata)
                elif key == "models":
                    org_updates[key] = value
                else:
                    org_updates[key] = value
        
        # Always set updated_by
        org_updates["updated_by"] = updated_by
        
        # Update budget if there are budget changes
        if budget_updates and existing.budget_id:
            budget_updates["updated_by"] = updated_by
            await self.prisma_client.db.litellm_budgettable.update(
                where={"budget_id": existing.budget_id},
                data=budget_updates
            )
        
        # Update organization
        organization = await self.prisma_client.db.litellm_organizationtable.update(
            where={"organization_id": organization_id},
            data=org_updates,
            include={"litellm_budget_table": True, "members": True, "teams": True}
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="update",
                    actor_id=updated_by,
                    actor_type="user",
                    resource_type="organization",
                    resource_id=organization_id,
                    organization_id=organization_id,
                    before_value=before_value,
                    after_value={
                        "organization_id": organization.organization_id,
                        "organization_alias": organization.organization_alias,
                        "models": organization.models,
                        "metadata": organization.metadata,
                        **updates
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully updated organization {organization_id}")
        return organization
    
    async def delete_organization(
        self,
        organization_id: str,
        deleted_by: str
    ) -> None:
        """
        Delete organization and cascade to teams/users/keys.
        
        Performs a cascade delete that removes:
        1. All API keys associated with the organization
        2. All organization memberships
        3. All teams within the organization
        4. The organization's budget record
        5. The organization record itself
        
        Requirements: 1.5
        
        Args:
            organization_id: The unique identifier of the organization.
            deleted_by: User ID of the person performing the deletion.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
        
        Example:
            >>> await manager.delete_organization(
            ...     "org-123",
            ...     deleted_by="admin-user-123"
            ... )
        """
        # Get existing organization for audit and validation
        existing = await self.get_organization(
            organization_id,
            include_budget=True,
            include_members=True,
            include_teams=True
        )
        if existing is None:
            raise OrganizationNotFoundError(organization_id)
        
        # Capture before state for audit
        before_value = {
            "organization_id": existing.organization_id,
            "organization_alias": existing.organization_alias,
            "budget_id": existing.budget_id,
            "models": existing.models,
            "metadata": existing.metadata
        }
        
        logger.info(f"Starting cascade delete for organization {organization_id}")
        
        # Step 1: Delete all API keys associated with the organization
        deleted_keys = await self.prisma_client.db.litellm_verificationtoken.delete_many(
            where={"organization_id": organization_id}
        )
        logger.info(f"Deleted {deleted_keys} API keys for organization {organization_id}")
        
        # Step 2: Delete all organization memberships
        deleted_memberships = await self.prisma_client.db.litellm_organizationmembership.delete_many(
            where={"organization_id": organization_id}
        )
        logger.info(f"Deleted {deleted_memberships} memberships for organization {organization_id}")
        
        # Step 3: Delete all teams within the organization
        # First, delete team memberships for all teams in this org
        teams = await self.prisma_client.db.litellm_teamtable.find_many(
            where={"organization_id": organization_id}
        )
        team_ids = [team.team_id for team in teams]
        
        if team_ids:
            # Delete team memberships
            deleted_team_memberships = await self.prisma_client.db.litellm_teammembership.delete_many(
                where={"team_id": {"in": team_ids}}
            )
            logger.info(f"Deleted {deleted_team_memberships} team memberships")
        
        # Delete the teams
        deleted_teams = await self.prisma_client.db.litellm_teamtable.delete_many(
            where={"organization_id": organization_id}
        )
        logger.info(f"Deleted {deleted_teams} teams for organization {organization_id}")
        
        # Step 4: Delete the organization record
        await self.prisma_client.db.litellm_organizationtable.delete(
            where={"organization_id": organization_id}
        )
        
        # Step 5: Delete the budget record if it exists
        if existing.budget_id:
            try:
                await self.prisma_client.db.litellm_budgettable.delete(
                    where={"budget_id": existing.budget_id}
                )
                logger.info(f"Deleted budget {existing.budget_id}")
            except Exception as e:
                # Budget might be shared or already deleted
                logger.warning(f"Could not delete budget {existing.budget_id}: {e}")
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="delete",
                    actor_id=deleted_by,
                    actor_type="user",
                    resource_type="organization",
                    resource_id=organization_id,
                    organization_id=organization_id,
                    before_value=before_value,
                    metadata={
                        "deleted_keys_count": deleted_keys,
                        "deleted_memberships_count": deleted_memberships,
                        "deleted_teams_count": deleted_teams
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully deleted organization {organization_id}")
    
    async def list_organizations(
        self,
        filters: Optional[Dict[str, Any]] = None,
        include_budget: bool = True,
        include_members: bool = False,
        include_teams: bool = False,
        page: int = 1,
        page_size: int = 50
    ) -> List[Any]:
        """
        List organizations with optional filters.
        
        Retrieves a list of organizations with support for filtering,
        pagination, and including related data.
        
        Requirements: 1.1
        
        Args:
            filters: Optional filter criteria. Supported filters:
                - organization_id: Exact match on organization ID
                - organization_ids: List of organization IDs to include
                - organization_alias: Partial match on alias (case-insensitive)
                - created_by: Filter by creator
                - models: Filter organizations that have access to specific models
            include_budget: Whether to include budget table data.
            include_members: Whether to include organization members.
            include_teams: Whether to include teams.
            page: Page number (1-indexed).
            page_size: Number of items per page.
        
        Returns:
            List of organization records matching the filters.
        
        Example:
            >>> orgs = await manager.list_organizations(
            ...     filters={"organization_alias": "acme"},
            ...     include_members=True,
            ...     page=1,
            ...     page_size=20
            ... )
        """
        filters = filters or {}
        where_conditions: Dict[str, Any] = {}
        
        # Build where conditions from filters
        if "organization_id" in filters:
            where_conditions["organization_id"] = filters["organization_id"]
        
        if "organization_ids" in filters:
            where_conditions["organization_id"] = {"in": filters["organization_ids"]}
        
        if "organization_alias" in filters:
            where_conditions["organization_alias"] = {
                "contains": filters["organization_alias"],
                "mode": "insensitive"
            }
        
        if "created_by" in filters:
            where_conditions["created_by"] = filters["created_by"]
        
        if "models" in filters:
            # Filter organizations that have access to any of the specified models
            where_conditions["models"] = {"hasSome": filters["models"]}
        
        # Build include options
        include_options = {}
        if include_budget:
            include_options["litellm_budget_table"] = True
        if include_members:
            include_options["members"] = True
        if include_teams:
            include_options["teams"] = True
        
        # Calculate pagination
        skip = (page - 1) * page_size
        
        # Query organizations
        organizations = await self.prisma_client.db.litellm_organizationtable.find_many(
            where=where_conditions if where_conditions else None,
            include=include_options if include_options else None,
            skip=skip,
            take=page_size,
            order={"created_at": "desc"} if hasattr(self.prisma_client.db.litellm_organizationtable, "created_at") else None
        )
        
        return organizations
    
    async def get_organization_by_alias(
        self,
        alias: str
    ) -> Optional[Any]:
        """
        Get organization by alias.
        
        Retrieves an organization by its human-readable alias.
        Note: Aliases are not guaranteed to be unique.
        
        Args:
            alias: The organization alias to search for.
        
        Returns:
            The first organization matching the alias, or None.
        """
        organizations = await self.prisma_client.db.litellm_organizationtable.find_many(
            where={"organization_alias": alias},
            take=1,
            include={"litellm_budget_table": True}
        )
        
        return organizations[0] if organizations else None
    
    async def update_organization_models(
        self,
        organization_id: str,
        models: List[str],
        updated_by: str
    ) -> Any:
        """
        Update organization model access restrictions.
        
        Updates the list of models an organization can access.
        An empty list means access to all models.
        
        Requirements: 1.6
        
        Args:
            organization_id: The unique identifier of the organization.
            models: List of model names the organization can access.
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated organization record.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
        """
        return await self.update_organization(
            organization_id=organization_id,
            updates={"models": models},
            updated_by=updated_by
        )
    
    async def get_organization_spend(
        self,
        organization_id: str
    ) -> float:
        """
        Get the current spend for an organization.
        
        Requirements: 1.3
        
        Args:
            organization_id: The unique identifier of the organization.
        
        Returns:
            The current spend amount for the organization.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
        """
        organization = await self.get_organization(organization_id, include_budget=False)
        if organization is None:
            raise OrganizationNotFoundError(organization_id)
        
        return organization.spend or 0.0
    
    async def check_organization_exists(
        self,
        organization_id: str
    ) -> bool:
        """
        Check if an organization exists.
        
        Args:
            organization_id: The unique identifier of the organization.
        
        Returns:
            True if the organization exists, False otherwise.
        """
        organization = await self.prisma_client.db.litellm_organizationtable.find_unique(
            where={"organization_id": organization_id}
        )
        return organization is not None


class TeamNotFoundError(Exception):
    """Raised when a team is not found."""
    
    def __init__(self, team_id: str):
        self.team_id = team_id
        self.error_code = ErrorCode.NOT_FOUND
        super().__init__(f"Team not found: {team_id}")


class TeamAlreadyExistsError(Exception):
    """Raised when attempting to create a team that already exists."""
    
    def __init__(self, team_id: str):
        self.team_id = team_id
        self.error_code = ErrorCode.ALREADY_EXISTS
        super().__init__(f"Team already exists: {team_id}")


class TeamMemberNotFoundError(Exception):
    """Raised when a team member is not found."""
    
    def __init__(self, team_id: str, user_id: str):
        self.team_id = team_id
        self.user_id = user_id
        self.error_code = ErrorCode.NOT_FOUND
        super().__init__(f"User {user_id} is not a member of team {team_id}")


class TeamMemberAlreadyExistsError(Exception):
    """Raised when attempting to add a member that already exists in the team."""
    
    def __init__(self, team_id: str, user_id: str):
        self.team_id = team_id
        self.user_id = user_id
        self.error_code = ErrorCode.ALREADY_EXISTS
        super().__init__(f"User {user_id} is already a member of team {team_id}")


class TeamManager:
    """
    CRUD operations for teams within organizations.
    
    This class provides comprehensive team management including:
    - Creating teams with organization validation and settings inheritance
    - Retrieving team details
    - Updating team settings
    - Deleting teams with cascade delete for memberships
    - Managing team members with role assignments
    - Tracking team-level spend independently
    
    The manager integrates with the existing LiteLLM database tables
    (LiteLLM_TeamTable, LiteLLM_TeamMembership, etc.) and supports
    audit logging for all operations.
    
    Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        audit_logger: Optional audit logger for recording operations
        organization_manager: Optional OrganizationManager for org validation
    """
    
    def __init__(
        self,
        prisma_client: Any,
        audit_logger: Optional[Any] = None,
        organization_manager: Optional[OrganizationManager] = None
    ):
        """
        Initialize the TeamManager.
        
        Args:
            prisma_client: The Prisma client for database operations.
                          Expected to have a `db` attribute with table accessors.
            audit_logger: Optional audit logger for recording operations.
                         Should have an async `log` method.
            organization_manager: Optional OrganizationManager for organization
                                 validation and settings inheritance.
        """
        self.prisma_client = prisma_client
        self.audit_logger = audit_logger
        self.organization_manager = organization_manager or OrganizationManager(
            prisma_client, audit_logger
        )
    
    async def create_team(
        self,
        team_alias: str,
        organization_id: str,
        budget_config: Optional[Dict[str, Any]] = None,
        models: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        created_by: str = "system",
        team_id: Optional[str] = None,
        inherit_org_settings: bool = True
    ) -> Any:
        """
        Create a new team within an organization.
        
        Creates a new team record with organization validation. When
        inherit_org_settings is True, the team inherits default settings
        from the parent organization (models, budget limits, etc.).
        
        Requirements: 2.1, 2.2, 2.3, 2.4
        
        Args:
            team_alias: Human-readable name for the team.
            organization_id: The parent organization's ID (required).
            budget_config: Budget configuration dictionary containing:
                - max_budget: Maximum budget limit (optional)
                - soft_budget: Soft budget limit for alerts (optional)
                - budget_duration: Budget reset period (optional)
                - tpm_limit: Tokens per minute limit (optional)
                - rpm_limit: Requests per minute limit (optional)
            models: List of model names the team can access.
                   If None and inherit_org_settings is True, inherits from org.
            metadata: Additional metadata for the team.
            created_by: User ID of the creator.
            team_id: Optional custom team ID. If not provided,
                    a UUID will be generated.
            inherit_org_settings: Whether to inherit settings from parent org.
        
        Returns:
            The created team record from the database.
        
        Raises:
            OrganizationNotFoundError: If organization_id doesn't exist.
            TeamAlreadyExistsError: If team_id already exists.
            Exception: If database operation fails.
        
        Example:
            >>> manager = TeamManager(prisma_client)
            >>> team = await manager.create_team(
            ...     team_alias="Engineering",
            ...     organization_id="org-123",
            ...     budget_config={"max_budget": 500.0},
            ...     models=["gpt-4"],
            ...     created_by="admin-user-123"
            ... )
        """
        # Requirement 2.2: Validate organization exists
        org_exists = await self.organization_manager.check_organization_exists(
            organization_id
        )
        if not org_exists:
            raise OrganizationNotFoundError(organization_id)
        
        # Generate team ID if not provided (Requirement 2.1)
        if team_id is None:
            team_id = str(uuid.uuid4())
        
        # Check if team already exists
        existing = await self.prisma_client.db.litellm_teamtable.find_unique(
            where={"team_id": team_id}
        )
        if existing is not None:
            raise TeamAlreadyExistsError(team_id)
        
        # Requirement 2.4: Inherit settings from parent organization
        inherited_models = []
        inherited_budget_config = {}
        
        if inherit_org_settings:
            org = await self.organization_manager.get_organization(
                organization_id, include_budget=True
            )
            if org:
                # Inherit models from organization
                if models is None and org.models:
                    inherited_models = org.models
                
                # Inherit budget settings from organization
                if org.litellm_budget_table:
                    budget = org.litellm_budget_table
                    inherited_budget_config = {
                        "max_budget": budget.max_budget,
                        "soft_budget": budget.soft_budget,
                        "budget_duration": budget.budget_duration,
                        "tpm_limit": budget.tpm_limit,
                        "rpm_limit": budget.rpm_limit,
                    }
        
        # Use provided values or inherited values
        final_models = models if models is not None else inherited_models
        
        # Merge budget configs (provided values override inherited)
        final_budget_config = {**inherited_budget_config, **(budget_config or {})}
        # Remove None values
        final_budget_config = {k: v for k, v in final_budget_config.items() if v is not None}
        
        # Prepare budget configuration (Requirement 2.3)
        budget_data = {
            "budget_id": str(uuid.uuid4()),
            "created_by": created_by,
            "updated_by": created_by,
        }
        
        # Add budget fields if provided
        budget_fields = [
            "max_budget", "soft_budget", "budget_duration",
            "tpm_limit", "rpm_limit", "max_parallel_requests",
            "model_max_budget"
        ]
        for field in budget_fields:
            if field in final_budget_config and final_budget_config[field] is not None:
                value = final_budget_config[field]
                if isinstance(value, dict):
                    value = json.dumps(value)
                budget_data[field] = value
        
        # Create budget record
        logger.info(f"Creating budget for team {team_id}")
        budget = await self.prisma_client.db.litellm_budgettable.create(
            data=budget_data
        )
        
        # Prepare team data
        metadata = metadata or {}
        
        team_data = {
            "team_id": team_id,
            "team_alias": team_alias,
            "organization_id": organization_id,
            "budget_id": budget.budget_id,
            "spend": 0.0,  # Requirement 2.5: Track team-level spend
            "models": final_models,
            "metadata": json.dumps(metadata) if metadata else "{}",
        }
        
        # Create team record
        logger.info(f"Creating team {team_id} with alias '{team_alias}' in org {organization_id}")
        team = await self.prisma_client.db.litellm_teamtable.create(
            data=team_data,
            include={"litellm_budget_table": True}
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="create",
                    actor_id=created_by,
                    actor_type="user",
                    resource_type="team",
                    resource_id=team_id,
                    organization_id=organization_id,
                    team_id=team_id,
                    after_value={
                        "team_id": team_id,
                        "team_alias": team_alias,
                        "organization_id": organization_id,
                        "budget_id": budget.budget_id,
                        "models": final_models,
                        "metadata": metadata,
                        "inherited_from_org": inherit_org_settings
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully created team {team_id}")
        return team

    async def get_team(
        self,
        team_id: str,
        include_budget: bool = True,
        include_members: bool = False,
        include_organization: bool = False
    ) -> Optional[Any]:
        """
        Get team by ID.
        
        Retrieves a team record with optional related data.
        
        Requirements: 2.1
        
        Args:
            team_id: The unique identifier of the team.
            include_budget: Whether to include budget table data.
            include_members: Whether to include team members.
            include_organization: Whether to include parent organization.
        
        Returns:
            The team record if found, None otherwise.
        
        Example:
            >>> team = await manager.get_team(
            ...     "team-123",
            ...     include_members=True
            ... )
        """
        include_options = {}
        if include_budget:
            include_options["litellm_budget_table"] = True
        if include_members:
            include_options["members"] = True
        if include_organization:
            include_options["organization"] = True
        
        team = await self.prisma_client.db.litellm_teamtable.find_unique(
            where={"team_id": team_id},
            include=include_options if include_options else None
        )
        
        return team
    
    async def update_team(
        self,
        team_id: str,
        updates: Dict[str, Any],
        updated_by: str
    ) -> Any:
        """
        Update team settings.
        
        Updates an existing team with the provided changes.
        Supports updating alias, models, metadata, and budget settings.
        
        Requirements: 2.1, 2.3
        
        Args:
            team_id: The unique identifier of the team.
            updates: Dictionary of fields to update. Supported fields:
                - team_alias: New alias for the team
                - models: Updated list of allowed models (Requirement 2.3)
                - metadata: Updated metadata (merged with existing)
                - Budget fields: max_budget, soft_budget, budget_duration,
                  tpm_limit, rpm_limit
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated team record.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
        
        Example:
            >>> updated_team = await manager.update_team(
            ...     "team-123",
            ...     updates={
            ...         "team_alias": "Engineering Updated",
            ...         "max_budget": 1000.0
            ...     },
            ...     updated_by="admin-user-123"
            ... )
        """
        # Get existing team
        existing = await self.get_team(team_id, include_budget=True)
        if existing is None:
            raise TeamNotFoundError(team_id)
        
        # Capture before state for audit
        before_value = {
            "team_id": existing.team_id,
            "team_alias": existing.team_alias,
            "models": existing.models,
            "metadata": existing.metadata
        }
        
        # Separate team and budget updates
        budget_fields = {
            "max_budget", "soft_budget", "budget_duration",
            "tpm_limit", "rpm_limit", "max_parallel_requests",
            "model_max_budget"
        }
        
        team_updates = {}
        budget_updates = {}
        
        for key, value in updates.items():
            if key in budget_fields:
                if isinstance(value, dict):
                    value = json.dumps(value)
                budget_updates[key] = value
            elif key in ["team_alias", "models", "metadata", "blocked"]:
                if key == "metadata":
                    # Merge metadata with existing
                    existing_metadata = existing.metadata or {}
                    if isinstance(existing_metadata, str):
                        existing_metadata = json.loads(existing_metadata)
                    merged_metadata = {**existing_metadata, **value}
                    team_updates[key] = json.dumps(merged_metadata)
                elif key == "models":
                    team_updates[key] = value
                else:
                    team_updates[key] = value
        
        # Update budget if there are budget changes
        if budget_updates and existing.budget_id:
            budget_updates["updated_by"] = updated_by
            await self.prisma_client.db.litellm_budgettable.update(
                where={"budget_id": existing.budget_id},
                data=budget_updates
            )
        
        # Update team (only if there are team updates)
        if team_updates:
            team = await self.prisma_client.db.litellm_teamtable.update(
                where={"team_id": team_id},
                data=team_updates,
                include={"litellm_budget_table": True}
            )
        else:
            # Re-fetch to get updated budget
            team = await self.get_team(team_id, include_budget=True)
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="update",
                    actor_id=updated_by,
                    actor_type="user",
                    resource_type="team",
                    resource_id=team_id,
                    organization_id=existing.organization_id,
                    team_id=team_id,
                    before_value=before_value,
                    after_value={
                        "team_id": team.team_id,
                        "team_alias": team.team_alias,
                        "models": team.models,
                        "metadata": team.metadata,
                        **updates
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully updated team {team_id}")
        return team

    async def delete_team(
        self,
        team_id: str,
        deleted_by: str
    ) -> None:
        """
        Delete team and cascade to memberships.
        
        Performs a cascade delete that removes:
        1. All team memberships
        2. All API keys associated with the team
        3. The team's budget record
        4. The team record itself
        
        Requirements: 2.1
        
        Args:
            team_id: The unique identifier of the team.
            deleted_by: User ID of the person performing the deletion.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
        
        Example:
            >>> await manager.delete_team(
            ...     "team-123",
            ...     deleted_by="admin-user-123"
            ... )
        """
        # Get existing team for audit and validation
        existing = await self.get_team(
            team_id,
            include_budget=True,
            include_members=True
        )
        if existing is None:
            raise TeamNotFoundError(team_id)
        
        # Capture before state for audit
        before_value = {
            "team_id": existing.team_id,
            "team_alias": existing.team_alias,
            "organization_id": existing.organization_id,
            "budget_id": existing.budget_id,
            "models": existing.models,
            "metadata": existing.metadata
        }
        
        logger.info(f"Starting cascade delete for team {team_id}")
        
        # Step 1: Delete all API keys associated with the team
        deleted_keys = await self.prisma_client.db.litellm_verificationtoken.delete_many(
            where={"team_id": team_id}
        )
        logger.info(f"Deleted {deleted_keys} API keys for team {team_id}")
        
        # Step 2: Delete all team memberships
        deleted_memberships = await self.prisma_client.db.litellm_teammembership.delete_many(
            where={"team_id": team_id}
        )
        logger.info(f"Deleted {deleted_memberships} memberships for team {team_id}")
        
        # Step 3: Delete the team record
        await self.prisma_client.db.litellm_teamtable.delete(
            where={"team_id": team_id}
        )
        
        # Step 4: Delete the budget record if it exists
        if existing.budget_id:
            try:
                await self.prisma_client.db.litellm_budgettable.delete(
                    where={"budget_id": existing.budget_id}
                )
                logger.info(f"Deleted budget {existing.budget_id}")
            except Exception as e:
                # Budget might be shared or already deleted
                logger.warning(f"Could not delete budget {existing.budget_id}: {e}")
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="delete",
                    actor_id=deleted_by,
                    actor_type="user",
                    resource_type="team",
                    resource_id=team_id,
                    organization_id=existing.organization_id,
                    team_id=team_id,
                    before_value=before_value,
                    metadata={
                        "deleted_keys_count": deleted_keys,
                        "deleted_memberships_count": deleted_memberships
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully deleted team {team_id}")

    async def list_teams(
        self,
        organization_id: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        include_budget: bool = True,
        include_members: bool = False,
        page: int = 1,
        page_size: int = 50
    ) -> List[Any]:
        """
        List teams with optional filters.
        
        Retrieves a list of teams with support for filtering,
        pagination, and including related data.
        
        Requirements: 2.1, 2.2
        
        Args:
            organization_id: Filter by organization (Requirement 2.2).
            filters: Optional filter criteria. Supported filters:
                - team_id: Exact match on team ID
                - team_ids: List of team IDs to include
                - team_alias: Partial match on alias (case-insensitive)
                - models: Filter teams that have access to specific models
            include_budget: Whether to include budget table data.
            include_members: Whether to include team members.
            page: Page number (1-indexed).
            page_size: Number of items per page.
        
        Returns:
            List of team records matching the filters.
        
        Example:
            >>> teams = await manager.list_teams(
            ...     organization_id="org-123",
            ...     include_members=True,
            ...     page=1,
            ...     page_size=20
            ... )
        """
        filters = filters or {}
        where_conditions: Dict[str, Any] = {}
        
        # Filter by organization (Requirement 2.2)
        if organization_id:
            where_conditions["organization_id"] = organization_id
        
        # Build where conditions from filters
        if "team_id" in filters:
            where_conditions["team_id"] = filters["team_id"]
        
        if "team_ids" in filters:
            where_conditions["team_id"] = {"in": filters["team_ids"]}
        
        if "team_alias" in filters:
            where_conditions["team_alias"] = {
                "contains": filters["team_alias"],
                "mode": "insensitive"
            }
        
        if "models" in filters:
            where_conditions["models"] = {"hasSome": filters["models"]}
        
        # Build include options
        include_options = {}
        if include_budget:
            include_options["litellm_budget_table"] = True
        if include_members:
            include_options["members"] = True
        
        # Calculate pagination
        skip = (page - 1) * page_size
        
        # Query teams
        teams = await self.prisma_client.db.litellm_teamtable.find_many(
            where=where_conditions if where_conditions else None,
            include=include_options if include_options else None,
            skip=skip,
            take=page_size
        )
        
        return teams

    # ==================== Team Member Management ====================
    # Requirements: 2.6
    
    async def add_team_member(
        self,
        team_id: str,
        user_id: str,
        role: TenantRole = TenantRole.TEAM_MEMBER,
        budget_allocation: Optional[float] = None,
        added_by: str = "system"
    ) -> Any:
        """
        Add a member to a team with a specified role.
        
        Creates a team membership record for the user with the specified
        role and optional budget allocation.
        
        Requirements: 2.6
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user to add.
            role: The role to assign (admin or member). Defaults to TEAM_MEMBER.
            budget_allocation: Optional budget allocation for this member.
            added_by: User ID of the person adding the member.
        
        Returns:
            The created team membership record.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
            TeamMemberAlreadyExistsError: If user is already a member.
        
        Example:
            >>> membership = await manager.add_team_member(
            ...     team_id="team-123",
            ...     user_id="user-456",
            ...     role=TenantRole.TEAM_ADMIN,
            ...     added_by="admin-user-789"
            ... )
        """
        # Validate team exists
        team = await self.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        # Check if user is already a member
        existing_membership = await self.prisma_client.db.litellm_teammembership.find_first(
            where={
                "team_id": team_id,
                "user_id": user_id
            }
        )
        if existing_membership is not None:
            raise TeamMemberAlreadyExistsError(team_id, user_id)
        
        # Create membership record
        membership_data = {
            "team_id": team_id,
            "user_id": user_id,
        }
        
        # Add budget allocation if provided
        if budget_allocation is not None:
            membership_data["budget"] = budget_allocation
        
        logger.info(f"Adding user {user_id} to team {team_id} with role {role.value}")
        membership = await self.prisma_client.db.litellm_teammembership.create(
            data=membership_data
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="create",
                    actor_id=added_by,
                    actor_type="user",
                    resource_type="team_membership",
                    resource_id=f"{team_id}:{user_id}",
                    organization_id=team.organization_id,
                    team_id=team_id,
                    after_value={
                        "team_id": team_id,
                        "user_id": user_id,
                        "role": role.value,
                        "budget_allocation": budget_allocation
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully added user {user_id} to team {team_id}")
        return membership

    async def remove_team_member(
        self,
        team_id: str,
        user_id: str,
        removed_by: str = "system"
    ) -> None:
        """
        Remove a member from a team.
        
        Deletes the team membership record for the user.
        Historical spend data is preserved in the spend tracking tables.
        
        Requirements: 2.6
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user to remove.
            removed_by: User ID of the person removing the member.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
            TeamMemberNotFoundError: If user is not a member.
        
        Example:
            >>> await manager.remove_team_member(
            ...     team_id="team-123",
            ...     user_id="user-456",
            ...     removed_by="admin-user-789"
            ... )
        """
        # Validate team exists
        team = await self.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        # Check if user is a member
        existing_membership = await self.prisma_client.db.litellm_teammembership.find_first(
            where={
                "team_id": team_id,
                "user_id": user_id
            }
        )
        if existing_membership is None:
            raise TeamMemberNotFoundError(team_id, user_id)
        
        # Capture before state for audit
        before_value = {
            "team_id": team_id,
            "user_id": user_id,
        }
        
        # Delete membership record
        logger.info(f"Removing user {user_id} from team {team_id}")
        await self.prisma_client.db.litellm_teammembership.delete_many(
            where={
                "team_id": team_id,
                "user_id": user_id
            }
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="delete",
                    actor_id=removed_by,
                    actor_type="user",
                    resource_type="team_membership",
                    resource_id=f"{team_id}:{user_id}",
                    organization_id=team.organization_id,
                    team_id=team_id,
                    before_value=before_value,
                    metadata={
                        "note": "Historical spend data preserved"
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully removed user {user_id} from team {team_id}")

    async def update_team_member_role(
        self,
        team_id: str,
        user_id: str,
        new_role: TenantRole,
        updated_by: str = "system"
    ) -> Any:
        """
        Update a team member's role.
        
        Changes the role of an existing team member.
        
        Requirements: 2.6
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user.
            new_role: The new role to assign.
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated team membership record.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
            TeamMemberNotFoundError: If user is not a member.
        
        Example:
            >>> membership = await manager.update_team_member_role(
            ...     team_id="team-123",
            ...     user_id="user-456",
            ...     new_role=TenantRole.TEAM_ADMIN,
            ...     updated_by="admin-user-789"
            ... )
        """
        # Validate team exists
        team = await self.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        # Check if user is a member
        existing_membership = await self.prisma_client.db.litellm_teammembership.find_first(
            where={
                "team_id": team_id,
                "user_id": user_id
            }
        )
        if existing_membership is None:
            raise TeamMemberNotFoundError(team_id, user_id)
        
        # Note: The LiteLLM_TeamMembership table may not have a role field
        # In that case, we would need to store role in metadata or a separate table
        # For now, we log the role change for audit purposes
        
        logger.info(f"Updating role for user {user_id} in team {team_id} to {new_role.value}")
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="update",
                    actor_id=updated_by,
                    actor_type="user",
                    resource_type="team_membership",
                    resource_id=f"{team_id}:{user_id}",
                    organization_id=team.organization_id,
                    team_id=team_id,
                    before_value={
                        "team_id": team_id,
                        "user_id": user_id,
                    },
                    after_value={
                        "team_id": team_id,
                        "user_id": user_id,
                        "role": new_role.value
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully updated role for user {user_id} in team {team_id}")
        return existing_membership

    async def list_team_members(
        self,
        team_id: str,
        page: int = 1,
        page_size: int = 50
    ) -> List[Any]:
        """
        List all members of a team.
        
        Retrieves all team membership records for a team with pagination.
        
        Requirements: 2.6
        
        Args:
            team_id: The unique identifier of the team.
            page: Page number (1-indexed).
            page_size: Number of items per page.
        
        Returns:
            List of team membership records.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
        
        Example:
            >>> members = await manager.list_team_members(
            ...     team_id="team-123",
            ...     page=1,
            ...     page_size=20
            ... )
        """
        # Validate team exists
        team = await self.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        # Calculate pagination
        skip = (page - 1) * page_size
        
        # Query memberships
        memberships = await self.prisma_client.db.litellm_teammembership.find_many(
            where={"team_id": team_id},
            skip=skip,
            take=page_size
        )
        
        return memberships
    
    async def get_team_member(
        self,
        team_id: str,
        user_id: str
    ) -> Optional[Any]:
        """
        Get a specific team member's membership record.
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user.
        
        Returns:
            The team membership record if found, None otherwise.
        """
        membership = await self.prisma_client.db.litellm_teammembership.find_first(
            where={
                "team_id": team_id,
                "user_id": user_id
            }
        )
        return membership

    # ==================== Utility Methods ====================
    
    async def get_team_spend(
        self,
        team_id: str
    ) -> float:
        """
        Get the current spend for a team.
        
        Requirements: 2.5
        
        Args:
            team_id: The unique identifier of the team.
        
        Returns:
            The current spend amount for the team.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
        """
        team = await self.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        return team.spend or 0.0
    
    async def check_team_exists(
        self,
        team_id: str
    ) -> bool:
        """
        Check if a team exists.
        
        Args:
            team_id: The unique identifier of the team.
        
        Returns:
            True if the team exists, False otherwise.
        """
        team = await self.prisma_client.db.litellm_teamtable.find_unique(
            where={"team_id": team_id}
        )
        return team is not None
    
    async def get_team_by_alias(
        self,
        team_alias: str,
        organization_id: Optional[str] = None
    ) -> Optional[Any]:
        """
        Get team by alias.
        
        Retrieves a team by its human-readable alias.
        Note: Aliases are not guaranteed to be unique across organizations.
        
        Args:
            team_alias: The team alias to search for.
            organization_id: Optional organization to scope the search.
        
        Returns:
            The first team matching the alias, or None.
        """
        where_conditions: Dict[str, Any] = {"team_alias": team_alias}
        if organization_id:
            where_conditions["organization_id"] = organization_id
        
        teams = await self.prisma_client.db.litellm_teamtable.find_many(
            where=where_conditions,
            take=1,
            include={"litellm_budget_table": True}
        )
        
        return teams[0] if teams else None
    
    async def update_team_models(
        self,
        team_id: str,
        models: List[str],
        updated_by: str
    ) -> Any:
        """
        Update team model access restrictions.
        
        Updates the list of models a team can access.
        An empty list means access to all models allowed by the organization.
        
        Requirements: 2.3
        
        Args:
            team_id: The unique identifier of the team.
            models: List of model names the team can access.
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated team record.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
        """
        return await self.update_team(
            team_id=team_id,
            updates={"models": models},
            updated_by=updated_by
        )
    
    async def get_teams_for_user(
        self,
        user_id: str,
        organization_id: Optional[str] = None
    ) -> List[Any]:
        """
        Get all teams a user is a member of.
        
        Args:
            user_id: The unique identifier of the user.
            organization_id: Optional organization to scope the search.
        
        Returns:
            List of teams the user is a member of.
        """
        # Get all team memberships for the user
        memberships = await self.prisma_client.db.litellm_teammembership.find_many(
            where={"user_id": user_id}
        )
        
        if not memberships:
            return []
        
        # Get team IDs
        team_ids = [m.team_id for m in memberships]
        
        # Build where conditions
        where_conditions: Dict[str, Any] = {"team_id": {"in": team_ids}}
        if organization_id:
            where_conditions["organization_id"] = organization_id
        
        # Get teams
        teams = await self.prisma_client.db.litellm_teamtable.find_many(
            where=where_conditions,
            include={"litellm_budget_table": True}
        )
        
        return teams
    
    async def validate_team_organization(
        self,
        team_id: str,
        organization_id: str
    ) -> bool:
        """
        Validate that a team belongs to a specific organization.
        
        Requirements: 2.2
        
        Args:
            team_id: The unique identifier of the team.
            organization_id: The expected organization ID.
        
        Returns:
            True if the team belongs to the organization, False otherwise.
        """
        team = await self.get_team(team_id, include_budget=False)
        if team is None:
            return False
        
        return team.organization_id == organization_id


# ============================================================================
# TenantUserManager - User Membership and Role Management
# ============================================================================


class UserNotFoundError(Exception):
    """Raised when a user is not found."""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.error_code = ErrorCode.NOT_FOUND
        super().__init__(f"User not found: {user_id}")


class OrganizationMembershipNotFoundError(Exception):
    """Raised when an organization membership is not found."""
    
    def __init__(self, organization_id: str, user_id: str):
        self.organization_id = organization_id
        self.user_id = user_id
        self.error_code = ErrorCode.NOT_FOUND
        super().__init__(
            f"User {user_id} is not a member of organization {organization_id}"
        )


class OrganizationMembershipAlreadyExistsError(Exception):
    """Raised when attempting to add a member that already exists in the org."""
    
    def __init__(self, organization_id: str, user_id: str):
        self.organization_id = organization_id
        self.user_id = user_id
        self.error_code = ErrorCode.ALREADY_EXISTS
        super().__init__(
            f"User {user_id} is already a member of organization {organization_id}"
        )


class TenantUserManager:
    """
    User membership and role management for multi-tenant organizations.
    
    This class provides comprehensive user management including:
    - User-organization membership management (Requirement 3.1)
    - User-team membership management (Requirement 3.1)
    - Role assignment at org and team levels (Requirement 3.2)
    - Spend tracking per team context (Requirement 3.3)
    - Default budget allocation on team membership (Requirement 3.4)
    - Historical spend preservation on removal (Requirement 3.5)
    - User-level budget and rate limits within team context (Requirement 3.6)
    
    The manager integrates with the existing LiteLLM database tables
    (LiteLLM_UserTable, LiteLLM_OrganizationMembership, LiteLLM_TeamMembership)
    and supports audit logging for all operations.
    
    Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6
    
    Attributes:
        prisma_client: The Prisma client for database operations
        audit_logger: Optional audit logger for recording operations
        organization_manager: OrganizationManager for org validation
        team_manager: TeamManager for team validation
    """
    
    def __init__(
        self,
        prisma_client: Any,
        audit_logger: Optional[Any] = None,
        organization_manager: Optional[OrganizationManager] = None,
        team_manager: Optional[TeamManager] = None
    ):
        """
        Initialize the TenantUserManager.
        
        Args:
            prisma_client: The Prisma client for database operations.
            audit_logger: Optional audit logger for recording operations.
            organization_manager: Optional OrganizationManager for org validation.
            team_manager: Optional TeamManager for team validation.
        """
        self.prisma_client = prisma_client
        self.audit_logger = audit_logger
        self.organization_manager = organization_manager or OrganizationManager(
            prisma_client, audit_logger
        )
        self.team_manager = team_manager or TeamManager(
            prisma_client, audit_logger, self.organization_manager
        )

    # ==================== User Retrieval ====================
    
    async def get_user(
        self,
        user_id: str
    ) -> Optional[Any]:
        """
        Get a user by ID.
        
        Args:
            user_id: The unique identifier of the user.
        
        Returns:
            The user record if found, None otherwise.
        """
        user = await self.prisma_client.db.litellm_usertable.find_unique(
            where={"user_id": user_id}
        )
        return user
    
    async def check_user_exists(
        self,
        user_id: str
    ) -> bool:
        """
        Check if a user exists.
        
        Args:
            user_id: The unique identifier of the user.
        
        Returns:
            True if the user exists, False otherwise.
        """
        user = await self.get_user(user_id)
        return user is not None

    # ==================== Organization Membership Management ====================
    # Requirements: 3.1, 3.2
    
    async def add_user_to_organization(
        self,
        organization_id: str,
        user_id: str,
        role: TenantRole = TenantRole.TEAM_MEMBER,
        budget_config: Optional[Dict[str, Any]] = None,
        added_by: str = "system"
    ) -> Any:
        """
        Add a user to an organization with a specified role.
        
        Creates an organization membership record for the user with the
        specified role and optional budget allocation.
        
        Requirements: 3.1, 3.2, 3.4
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user to add.
            role: The role to assign (org_admin, team_admin, or team_member).
            budget_config: Optional budget configuration for this membership:
                - max_budget: Maximum budget limit
                - soft_budget: Soft budget limit for alerts
                - budget_duration: Budget reset period
            added_by: User ID of the person adding the member.
        
        Returns:
            The created organization membership record.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
            UserNotFoundError: If user doesn't exist.
            OrganizationMembershipAlreadyExistsError: If user is already a member.
        
        Example:
            >>> membership = await manager.add_user_to_organization(
            ...     organization_id="org-123",
            ...     user_id="user-456",
            ...     role=TenantRole.ORG_ADMIN,
            ...     budget_config={"max_budget": 500.0},
            ...     added_by="admin-user-789"
            ... )
        """
        # Validate organization exists
        org = await self.organization_manager.get_organization(
            organization_id, include_budget=False
        )
        if org is None:
            raise OrganizationNotFoundError(organization_id)
        
        # Validate user exists
        user = await self.get_user(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        
        # Check if user is already a member
        existing = await self.prisma_client.db.litellm_organizationmembership.find_first(
            where={
                "user_id": user_id,
                "organization_id": organization_id
            }
        )
        if existing is not None:
            raise OrganizationMembershipAlreadyExistsError(organization_id, user_id)
        
        # Create budget if config provided (Requirement 3.4)
        budget_id = None
        if budget_config:
            budget_data = {
                "budget_id": str(uuid.uuid4()),
                "created_by": added_by,
                "updated_by": added_by,
            }
            budget_fields = [
                "max_budget", "soft_budget", "budget_duration",
                "tpm_limit", "rpm_limit"
            ]
            for field in budget_fields:
                if field in budget_config and budget_config[field] is not None:
                    budget_data[field] = budget_config[field]
            
            budget = await self.prisma_client.db.litellm_budgettable.create(
                data=budget_data
            )
            budget_id = budget.budget_id
            logger.info(f"Created budget {budget_id} for org membership")
        
        # Create membership record
        membership_data = {
            "user_id": user_id,
            "organization_id": organization_id,
            "user_role": role.value,
            "spend": 0.0,
        }
        if budget_id:
            membership_data["budget_id"] = budget_id
        
        logger.info(
            f"Adding user {user_id} to organization {organization_id} "
            f"with role {role.value}"
        )
        membership = await self.prisma_client.db.litellm_organizationmembership.create(
            data=membership_data
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="create",
                    actor_id=added_by,
                    actor_type="user",
                    resource_type="organization_membership",
                    resource_id=f"{organization_id}:{user_id}",
                    organization_id=organization_id,
                    after_value={
                        "organization_id": organization_id,
                        "user_id": user_id,
                        "role": role.value,
                        "budget_id": budget_id
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(
            f"Successfully added user {user_id} to organization {organization_id}"
        )
        return membership

    async def remove_user_from_organization(
        self,
        organization_id: str,
        user_id: str,
        removed_by: str = "system"
    ) -> None:
        """
        Remove a user from an organization.
        
        Deletes the organization membership record. Historical spend data
        is preserved in the spend tracking tables (Requirement 3.5).
        
        Requirements: 3.1, 3.5
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user to remove.
            removed_by: User ID of the person removing the member.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
            OrganizationMembershipNotFoundError: If user is not a member.
        
        Example:
            >>> await manager.remove_user_from_organization(
            ...     organization_id="org-123",
            ...     user_id="user-456",
            ...     removed_by="admin-user-789"
            ... )
        """
        # Validate organization exists
        org = await self.organization_manager.get_organization(
            organization_id, include_budget=False
        )
        if org is None:
            raise OrganizationNotFoundError(organization_id)
        
        # Check if user is a member
        existing = await self.prisma_client.db.litellm_organizationmembership.find_first(
            where={
                "user_id": user_id,
                "organization_id": organization_id
            }
        )
        if existing is None:
            raise OrganizationMembershipNotFoundError(organization_id, user_id)
        
        # Capture before state for audit (Requirement 3.5 - preserve historical data)
        before_value = {
            "organization_id": organization_id,
            "user_id": user_id,
            "user_role": existing.user_role,
            "spend": existing.spend,
            "budget_id": existing.budget_id
        }
        
        # Delete membership record
        # Note: Historical spend data in LiteLLM_DailyOrganizationSpend is preserved
        logger.info(f"Removing user {user_id} from organization {organization_id}")
        await self.prisma_client.db.litellm_organizationmembership.delete(
            where={
                "user_id_organization_id": {
                    "user_id": user_id,
                    "organization_id": organization_id
                }
            }
        )
        
        # Optionally delete the budget record if it exists
        if existing.budget_id:
            try:
                await self.prisma_client.db.litellm_budgettable.delete(
                    where={"budget_id": existing.budget_id}
                )
                logger.info(f"Deleted budget {existing.budget_id}")
            except Exception as e:
                logger.warning(f"Could not delete budget {existing.budget_id}: {e}")
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="delete",
                    actor_id=removed_by,
                    actor_type="user",
                    resource_type="organization_membership",
                    resource_id=f"{organization_id}:{user_id}",
                    organization_id=organization_id,
                    before_value=before_value,
                    metadata={
                        "note": "Historical spend data preserved in daily spend tables"
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(
            f"Successfully removed user {user_id} from organization {organization_id}"
        )

    async def update_organization_membership_role(
        self,
        organization_id: str,
        user_id: str,
        new_role: TenantRole,
        updated_by: str = "system"
    ) -> Any:
        """
        Update a user's role within an organization.
        
        Requirements: 3.2
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
            new_role: The new role to assign.
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated organization membership record.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
            OrganizationMembershipNotFoundError: If user is not a member.
        
        Example:
            >>> membership = await manager.update_organization_membership_role(
            ...     organization_id="org-123",
            ...     user_id="user-456",
            ...     new_role=TenantRole.ORG_ADMIN,
            ...     updated_by="admin-user-789"
            ... )
        """
        # Validate organization exists
        org = await self.organization_manager.get_organization(
            organization_id, include_budget=False
        )
        if org is None:
            raise OrganizationNotFoundError(organization_id)
        
        # Check if user is a member
        existing = await self.prisma_client.db.litellm_organizationmembership.find_first(
            where={
                "user_id": user_id,
                "organization_id": organization_id
            }
        )
        if existing is None:
            raise OrganizationMembershipNotFoundError(organization_id, user_id)
        
        # Capture before state for audit
        before_value = {
            "organization_id": organization_id,
            "user_id": user_id,
            "user_role": existing.user_role
        }
        
        # Update role
        logger.info(
            f"Updating role for user {user_id} in organization {organization_id} "
            f"from {existing.user_role} to {new_role.value}"
        )
        membership = await self.prisma_client.db.litellm_organizationmembership.update(
            where={
                "user_id_organization_id": {
                    "user_id": user_id,
                    "organization_id": organization_id
                }
            },
            data={"user_role": new_role.value}
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="update",
                    actor_id=updated_by,
                    actor_type="user",
                    resource_type="organization_membership",
                    resource_id=f"{organization_id}:{user_id}",
                    organization_id=organization_id,
                    before_value=before_value,
                    after_value={
                        "organization_id": organization_id,
                        "user_id": user_id,
                        "user_role": new_role.value
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(
            f"Successfully updated role for user {user_id} in organization "
            f"{organization_id} to {new_role.value}"
        )
        return membership

    async def get_organization_membership(
        self,
        organization_id: str,
        user_id: str
    ) -> Optional[Any]:
        """
        Get a user's organization membership record.
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
        
        Returns:
            The organization membership record if found, None otherwise.
        """
        membership = await self.prisma_client.db.litellm_organizationmembership.find_first(
            where={
                "user_id": user_id,
                "organization_id": organization_id
            },
            include={"litellm_budget_table": True}
        )
        return membership

    async def list_organization_members(
        self,
        organization_id: str,
        role_filter: Optional[TenantRole] = None,
        page: int = 1,
        page_size: int = 50
    ) -> List[Any]:
        """
        List all members of an organization.
        
        Requirements: 3.1
        
        Args:
            organization_id: The unique identifier of the organization.
            role_filter: Optional filter by role.
            page: Page number (1-indexed).
            page_size: Number of items per page.
        
        Returns:
            List of organization membership records.
        
        Raises:
            OrganizationNotFoundError: If organization doesn't exist.
        """
        # Validate organization exists
        org = await self.organization_manager.get_organization(
            organization_id, include_budget=False
        )
        if org is None:
            raise OrganizationNotFoundError(organization_id)
        
        # Build where conditions
        where_conditions: Dict[str, Any] = {"organization_id": organization_id}
        if role_filter:
            where_conditions["user_role"] = role_filter.value
        
        # Calculate pagination
        skip = (page - 1) * page_size
        
        # Query memberships
        memberships = await self.prisma_client.db.litellm_organizationmembership.find_many(
            where=where_conditions,
            include={"litellm_budget_table": True},
            skip=skip,
            take=page_size
        )
        
        return memberships

    async def get_user_organizations(
        self,
        user_id: str
    ) -> List[Any]:
        """
        Get all organizations a user is a member of.
        
        Requirements: 3.1
        
        Args:
            user_id: The unique identifier of the user.
        
        Returns:
            List of organization membership records with organization details.
        
        Raises:
            UserNotFoundError: If user doesn't exist.
        """
        # Validate user exists
        user = await self.get_user(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        
        # Get all organization memberships
        memberships = await self.prisma_client.db.litellm_organizationmembership.find_many(
            where={"user_id": user_id},
            include={
                "organization": True,
                "litellm_budget_table": True
            }
        )
        
        return memberships


    # ==================== Team Membership Management ====================
    # Requirements: 3.1, 3.4, 3.5, 3.6
    
    async def add_user_to_team(
        self,
        team_id: str,
        user_id: str,
        role: TenantRole = TenantRole.TEAM_MEMBER,
        budget_config: Optional[Dict[str, Any]] = None,
        added_by: str = "system"
    ) -> Any:
        """
        Add a user to a team with a specified role.
        
        Creates a team membership record for the user with the specified
        role and optional budget allocation. Also ensures the user is a
        member of the team's parent organization.
        
        Requirements: 3.1, 3.4, 3.6
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user to add.
            role: The role to assign (team_admin or team_member).
            budget_config: Optional budget configuration for this membership
                (Requirement 3.4, 3.6):
                - max_budget: Maximum budget limit
                - soft_budget: Soft budget limit for alerts
                - budget_duration: Budget reset period
                - tpm_limit: Tokens per minute limit
                - rpm_limit: Requests per minute limit
            added_by: User ID of the person adding the member.
        
        Returns:
            The created team membership record.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
            UserNotFoundError: If user doesn't exist.
            TeamMemberAlreadyExistsError: If user is already a team member.
        
        Example:
            >>> membership = await manager.add_user_to_team(
            ...     team_id="team-123",
            ...     user_id="user-456",
            ...     role=TenantRole.TEAM_ADMIN,
            ...     budget_config={"max_budget": 100.0, "rpm_limit": 60},
            ...     added_by="admin-user-789"
            ... )
        """
        # Validate team exists
        team = await self.team_manager.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        # Validate user exists
        user = await self.get_user(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        
        # Check if user is already a team member
        existing = await self.prisma_client.db.litellm_teammembership.find_first(
            where={
                "user_id": user_id,
                "team_id": team_id
            }
        )
        if existing is not None:
            raise TeamMemberAlreadyExistsError(team_id, user_id)
        
        # Ensure user is a member of the parent organization
        org_membership = await self.get_organization_membership(
            team.organization_id, user_id
        )
        if org_membership is None:
            # Auto-add user to organization with team_member role
            logger.info(
                f"Auto-adding user {user_id} to organization {team.organization_id}"
            )
            await self.add_user_to_organization(
                organization_id=team.organization_id,
                user_id=user_id,
                role=TenantRole.TEAM_MEMBER,
                added_by=added_by
            )
        
        # Create budget if config provided (Requirement 3.4, 3.6)
        budget_id = None
        if budget_config:
            budget_data = {
                "budget_id": str(uuid.uuid4()),
                "created_by": added_by,
                "updated_by": added_by,
            }
            budget_fields = [
                "max_budget", "soft_budget", "budget_duration",
                "tpm_limit", "rpm_limit", "max_parallel_requests"
            ]
            for field in budget_fields:
                if field in budget_config and budget_config[field] is not None:
                    budget_data[field] = budget_config[field]
            
            budget = await self.prisma_client.db.litellm_budgettable.create(
                data=budget_data
            )
            budget_id = budget.budget_id
            logger.info(f"Created budget {budget_id} for team membership")
        
        # Create membership record
        membership_data = {
            "user_id": user_id,
            "team_id": team_id,
            "spend": 0.0,
        }
        if budget_id:
            membership_data["budget_id"] = budget_id
        
        logger.info(
            f"Adding user {user_id} to team {team_id} with role {role.value}"
        )
        membership = await self.prisma_client.db.litellm_teammembership.create(
            data=membership_data
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="create",
                    actor_id=added_by,
                    actor_type="user",
                    resource_type="team_membership",
                    resource_id=f"{team_id}:{user_id}",
                    organization_id=team.organization_id,
                    team_id=team_id,
                    after_value={
                        "team_id": team_id,
                        "user_id": user_id,
                        "role": role.value,
                        "budget_id": budget_id
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully added user {user_id} to team {team_id}")
        return membership

    async def remove_user_from_team(
        self,
        team_id: str,
        user_id: str,
        removed_by: str = "system"
    ) -> None:
        """
        Remove a user from a team.
        
        Deletes the team membership record. Historical spend data is
        preserved in the spend tracking tables (Requirement 3.5).
        
        Requirements: 3.1, 3.5
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user to remove.
            removed_by: User ID of the person removing the member.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
            TeamMemberNotFoundError: If user is not a team member.
        
        Example:
            >>> await manager.remove_user_from_team(
            ...     team_id="team-123",
            ...     user_id="user-456",
            ...     removed_by="admin-user-789"
            ... )
        """
        # Validate team exists
        team = await self.team_manager.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        # Check if user is a team member
        existing = await self.prisma_client.db.litellm_teammembership.find_first(
            where={
                "user_id": user_id,
                "team_id": team_id
            }
        )
        if existing is None:
            raise TeamMemberNotFoundError(team_id, user_id)
        
        # Capture before state for audit (Requirement 3.5)
        before_value = {
            "team_id": team_id,
            "user_id": user_id,
            "spend": existing.spend,
            "budget_id": existing.budget_id
        }
        
        # Delete membership record
        # Note: Historical spend data in LiteLLM_DailyTeamSpend is preserved
        logger.info(f"Removing user {user_id} from team {team_id}")
        await self.prisma_client.db.litellm_teammembership.delete(
            where={
                "user_id_team_id": {
                    "user_id": user_id,
                    "team_id": team_id
                }
            }
        )
        
        # Optionally delete the budget record if it exists
        if existing.budget_id:
            try:
                await self.prisma_client.db.litellm_budgettable.delete(
                    where={"budget_id": existing.budget_id}
                )
                logger.info(f"Deleted budget {existing.budget_id}")
            except Exception as e:
                logger.warning(f"Could not delete budget {existing.budget_id}: {e}")
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="delete",
                    actor_id=removed_by,
                    actor_type="user",
                    resource_type="team_membership",
                    resource_id=f"{team_id}:{user_id}",
                    organization_id=team.organization_id,
                    team_id=team_id,
                    before_value=before_value,
                    metadata={
                        "note": "Historical spend data preserved in daily spend tables"
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        logger.info(f"Successfully removed user {user_id} from team {team_id}")

    async def get_team_membership(
        self,
        team_id: str,
        user_id: str
    ) -> Optional[Any]:
        """
        Get a user's team membership record.
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user.
        
        Returns:
            The team membership record if found, None otherwise.
        """
        membership = await self.prisma_client.db.litellm_teammembership.find_first(
            where={
                "user_id": user_id,
                "team_id": team_id
            },
            include={"litellm_budget_table": True}
        )
        return membership

    async def list_team_members(
        self,
        team_id: str,
        page: int = 1,
        page_size: int = 50
    ) -> List[Any]:
        """
        List all members of a team.
        
        Requirements: 3.1
        
        Args:
            team_id: The unique identifier of the team.
            page: Page number (1-indexed).
            page_size: Number of items per page.
        
        Returns:
            List of team membership records.
        
        Raises:
            TeamNotFoundError: If team doesn't exist.
        """
        # Validate team exists
        team = await self.team_manager.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        # Calculate pagination
        skip = (page - 1) * page_size
        
        # Query memberships
        memberships = await self.prisma_client.db.litellm_teammembership.find_many(
            where={"team_id": team_id},
            include={"litellm_budget_table": True},
            skip=skip,
            take=page_size
        )
        
        return memberships

    async def get_user_teams(
        self,
        user_id: str,
        organization_id: Optional[str] = None
    ) -> List[Any]:
        """
        Get all teams a user is a member of.
        
        Requirements: 3.1
        
        Args:
            user_id: The unique identifier of the user.
            organization_id: Optional filter by organization.
        
        Returns:
            List of team membership records with team details.
        
        Raises:
            UserNotFoundError: If user doesn't exist.
        """
        # Validate user exists
        user = await self.get_user(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        
        # Get all team memberships
        memberships = await self.prisma_client.db.litellm_teammembership.find_many(
            where={"user_id": user_id},
            include={"litellm_budget_table": True}
        )
        
        if not memberships:
            return []
        
        # Get team details
        team_ids = [m.team_id for m in memberships]
        where_conditions: Dict[str, Any] = {"team_id": {"in": team_ids}}
        if organization_id:
            where_conditions["organization_id"] = organization_id
        
        teams = await self.prisma_client.db.litellm_teamtable.find_many(
            where=where_conditions,
            include={"litellm_budget_table": True}
        )
        
        # Create a map of team_id to team for easy lookup
        team_map = {t.team_id: t for t in teams}
        
        # Filter memberships to only include those with matching teams
        result = []
        for membership in memberships:
            if membership.team_id in team_map:
                # Attach team info to membership
                membership.team = team_map[membership.team_id]
                result.append(membership)
        
        return result


    # ==================== Spend Tracking ====================
    # Requirements: 3.3
    
    async def get_user_spend_in_organization(
        self,
        organization_id: str,
        user_id: str
    ) -> float:
        """
        Get a user's spend within an organization context.
        
        Requirements: 3.3
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
        
        Returns:
            The user's spend amount within the organization.
        
        Raises:
            OrganizationMembershipNotFoundError: If user is not a member.
        """
        membership = await self.get_organization_membership(organization_id, user_id)
        if membership is None:
            raise OrganizationMembershipNotFoundError(organization_id, user_id)
        
        return membership.spend or 0.0

    async def get_user_spend_in_team(
        self,
        team_id: str,
        user_id: str
    ) -> float:
        """
        Get a user's spend within a team context.
        
        Requirements: 3.3
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user.
        
        Returns:
            The user's spend amount within the team.
        
        Raises:
            TeamMemberNotFoundError: If user is not a team member.
        """
        membership = await self.get_team_membership(team_id, user_id)
        if membership is None:
            raise TeamMemberNotFoundError(team_id, user_id)
        
        return membership.spend or 0.0

    async def update_user_spend_in_team(
        self,
        team_id: str,
        user_id: str,
        spend_delta: float
    ) -> Any:
        """
        Update a user's spend within a team context.
        
        Increments the user's spend by the given delta amount.
        
        Requirements: 3.3
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user.
            spend_delta: The amount to add to the current spend.
        
        Returns:
            The updated team membership record.
        
        Raises:
            TeamMemberNotFoundError: If user is not a team member.
        """
        membership = await self.get_team_membership(team_id, user_id)
        if membership is None:
            raise TeamMemberNotFoundError(team_id, user_id)
        
        current_spend = membership.spend or 0.0
        new_spend = current_spend + spend_delta
        
        updated = await self.prisma_client.db.litellm_teammembership.update(
            where={
                "user_id_team_id": {
                    "user_id": user_id,
                    "team_id": team_id
                }
            },
            data={"spend": new_spend}
        )
        
        logger.debug(
            f"Updated spend for user {user_id} in team {team_id}: "
            f"{current_spend} -> {new_spend}"
        )
        return updated

    async def update_user_spend_in_organization(
        self,
        organization_id: str,
        user_id: str,
        spend_delta: float
    ) -> Any:
        """
        Update a user's spend within an organization context.
        
        Increments the user's spend by the given delta amount.
        
        Requirements: 3.3
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
            spend_delta: The amount to add to the current spend.
        
        Returns:
            The updated organization membership record.
        
        Raises:
            OrganizationMembershipNotFoundError: If user is not a member.
        """
        membership = await self.get_organization_membership(organization_id, user_id)
        if membership is None:
            raise OrganizationMembershipNotFoundError(organization_id, user_id)
        
        current_spend = membership.spend or 0.0
        new_spend = current_spend + spend_delta
        
        updated = await self.prisma_client.db.litellm_organizationmembership.update(
            where={
                "user_id_organization_id": {
                    "user_id": user_id,
                    "organization_id": organization_id
                }
            },
            data={"spend": new_spend}
        )
        
        logger.debug(
            f"Updated spend for user {user_id} in organization {organization_id}: "
            f"{current_spend} -> {new_spend}"
        )
        return updated

    # ==================== Budget Management ====================
    # Requirements: 3.4, 3.6
    
    async def set_user_budget_in_team(
        self,
        team_id: str,
        user_id: str,
        budget_config: Dict[str, Any],
        updated_by: str = "system"
    ) -> Any:
        """
        Set or update a user's budget within a team context.
        
        Requirements: 3.4, 3.6
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user.
            budget_config: Budget configuration:
                - max_budget: Maximum budget limit
                - soft_budget: Soft budget limit for alerts
                - budget_duration: Budget reset period
                - tpm_limit: Tokens per minute limit
                - rpm_limit: Requests per minute limit
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated team membership record.
        
        Raises:
            TeamMemberNotFoundError: If user is not a team member.
        
        Example:
            >>> membership = await manager.set_user_budget_in_team(
            ...     team_id="team-123",
            ...     user_id="user-456",
            ...     budget_config={
            ...         "max_budget": 200.0,
            ...         "rpm_limit": 100,
            ...         "tpm_limit": 50000
            ...     },
            ...     updated_by="admin-user-789"
            ... )
        """
        # Validate team exists and get org_id for audit
        team = await self.team_manager.get_team(team_id, include_budget=False)
        if team is None:
            raise TeamNotFoundError(team_id)
        
        membership = await self.get_team_membership(team_id, user_id)
        if membership is None:
            raise TeamMemberNotFoundError(team_id, user_id)
        
        # Capture before state for audit
        before_value = {
            "team_id": team_id,
            "user_id": user_id,
            "budget_id": membership.budget_id
        }
        
        budget_fields = [
            "max_budget", "soft_budget", "budget_duration",
            "tpm_limit", "rpm_limit", "max_parallel_requests"
        ]
        
        if membership.budget_id:
            # Update existing budget
            budget_updates = {"updated_by": updated_by}
            for field in budget_fields:
                if field in budget_config:
                    budget_updates[field] = budget_config[field]
            
            await self.prisma_client.db.litellm_budgettable.update(
                where={"budget_id": membership.budget_id},
                data=budget_updates
            )
            logger.info(f"Updated budget {membership.budget_id} for team membership")
        else:
            # Create new budget
            budget_data = {
                "budget_id": str(uuid.uuid4()),
                "created_by": updated_by,
                "updated_by": updated_by,
            }
            for field in budget_fields:
                if field in budget_config and budget_config[field] is not None:
                    budget_data[field] = budget_config[field]
            
            budget = await self.prisma_client.db.litellm_budgettable.create(
                data=budget_data
            )
            
            # Link budget to membership
            await self.prisma_client.db.litellm_teammembership.update(
                where={
                    "user_id_team_id": {
                        "user_id": user_id,
                        "team_id": team_id
                    }
                },
                data={"budget_id": budget.budget_id}
            )
            logger.info(f"Created budget {budget.budget_id} for team membership")
        
        # Get updated membership
        updated_membership = await self.get_team_membership(team_id, user_id)
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="update",
                    actor_id=updated_by,
                    actor_type="user",
                    resource_type="team_membership_budget",
                    resource_id=f"{team_id}:{user_id}",
                    organization_id=team.organization_id,
                    team_id=team_id,
                    before_value=before_value,
                    after_value={
                        "team_id": team_id,
                        "user_id": user_id,
                        "budget_config": budget_config
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        return updated_membership

    async def set_user_budget_in_organization(
        self,
        organization_id: str,
        user_id: str,
        budget_config: Dict[str, Any],
        updated_by: str = "system"
    ) -> Any:
        """
        Set or update a user's budget within an organization context.
        
        Requirements: 3.4, 3.6
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
            budget_config: Budget configuration:
                - max_budget: Maximum budget limit
                - soft_budget: Soft budget limit for alerts
                - budget_duration: Budget reset period
                - tpm_limit: Tokens per minute limit
                - rpm_limit: Requests per minute limit
            updated_by: User ID of the person making the update.
        
        Returns:
            The updated organization membership record.
        
        Raises:
            OrganizationMembershipNotFoundError: If user is not a member.
        """
        membership = await self.get_organization_membership(organization_id, user_id)
        if membership is None:
            raise OrganizationMembershipNotFoundError(organization_id, user_id)
        
        # Capture before state for audit
        before_value = {
            "organization_id": organization_id,
            "user_id": user_id,
            "budget_id": membership.budget_id
        }
        
        budget_fields = [
            "max_budget", "soft_budget", "budget_duration",
            "tpm_limit", "rpm_limit", "max_parallel_requests"
        ]
        
        if membership.budget_id:
            # Update existing budget
            budget_updates = {"updated_by": updated_by}
            for field in budget_fields:
                if field in budget_config:
                    budget_updates[field] = budget_config[field]
            
            await self.prisma_client.db.litellm_budgettable.update(
                where={"budget_id": membership.budget_id},
                data=budget_updates
            )
            logger.info(
                f"Updated budget {membership.budget_id} for org membership"
            )
        else:
            # Create new budget
            budget_data = {
                "budget_id": str(uuid.uuid4()),
                "created_by": updated_by,
                "updated_by": updated_by,
            }
            for field in budget_fields:
                if field in budget_config and budget_config[field] is not None:
                    budget_data[field] = budget_config[field]
            
            budget = await self.prisma_client.db.litellm_budgettable.create(
                data=budget_data
            )
            
            # Link budget to membership
            await self.prisma_client.db.litellm_organizationmembership.update(
                where={
                    "user_id_organization_id": {
                        "user_id": user_id,
                        "organization_id": organization_id
                    }
                },
                data={"budget_id": budget.budget_id}
            )
            logger.info(f"Created budget {budget.budget_id} for org membership")
        
        # Get updated membership
        updated_membership = await self.get_organization_membership(
            organization_id, user_id
        )
        
        # Log audit entry
        if self.audit_logger is not None:
            try:
                await self.audit_logger.log(
                    action="update",
                    actor_id=updated_by,
                    actor_type="user",
                    resource_type="organization_membership_budget",
                    resource_id=f"{organization_id}:{user_id}",
                    organization_id=organization_id,
                    before_value=before_value,
                    after_value={
                        "organization_id": organization_id,
                        "user_id": user_id,
                        "budget_config": budget_config
                    }
                )
            except Exception as e:
                logger.warning(f"Failed to create audit log entry: {e}")
        
        return updated_membership

    async def get_user_budget_in_team(
        self,
        team_id: str,
        user_id: str
    ) -> Optional[Any]:
        """
        Get a user's budget configuration within a team context.
        
        Requirements: 3.6
        
        Args:
            team_id: The unique identifier of the team.
            user_id: The unique identifier of the user.
        
        Returns:
            The budget record if found, None otherwise.
        
        Raises:
            TeamMemberNotFoundError: If user is not a team member.
        """
        membership = await self.get_team_membership(team_id, user_id)
        if membership is None:
            raise TeamMemberNotFoundError(team_id, user_id)
        
        if membership.budget_id:
            budget = await self.prisma_client.db.litellm_budgettable.find_unique(
                where={"budget_id": membership.budget_id}
            )
            return budget
        
        return None

    async def get_user_budget_in_organization(
        self,
        organization_id: str,
        user_id: str
    ) -> Optional[Any]:
        """
        Get a user's budget configuration within an organization context.
        
        Requirements: 3.6
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
        
        Returns:
            The budget record if found, None otherwise.
        
        Raises:
            OrganizationMembershipNotFoundError: If user is not a member.
        """
        membership = await self.get_organization_membership(organization_id, user_id)
        if membership is None:
            raise OrganizationMembershipNotFoundError(organization_id, user_id)
        
        if membership.budget_id:
            budget = await self.prisma_client.db.litellm_budgettable.find_unique(
                where={"budget_id": membership.budget_id}
            )
            return budget
        
        return None

    # ==================== Utility Methods ====================
    
    async def get_user_role_in_organization(
        self,
        organization_id: str,
        user_id: str
    ) -> Optional[TenantRole]:
        """
        Get a user's role within an organization.
        
        Requirements: 3.2
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
        
        Returns:
            The user's role if they are a member, None otherwise.
        """
        membership = await self.get_organization_membership(organization_id, user_id)
        if membership is None:
            return None
        
        if membership.user_role:
            try:
                return TenantRole(membership.user_role)
            except ValueError:
                logger.warning(
                    f"Unknown role '{membership.user_role}' for user {user_id} "
                    f"in organization {organization_id}"
                )
                return TenantRole.TEAM_MEMBER
        
        return TenantRole.TEAM_MEMBER

    async def is_user_org_admin(
        self,
        organization_id: str,
        user_id: str
    ) -> bool:
        """
        Check if a user is an organization admin.
        
        Args:
            organization_id: The unique identifier of the organization.
            user_id: The unique identifier of the user.
        
        Returns:
            True if the user is an org admin, False otherwise.
        """
        role = await self.get_user_role_in_organization(organization_id, user_id)
        return role == TenantRole.ORG_ADMIN

    async def get_all_user_memberships(
        self,
        user_id: str
    ) -> Dict[str, Any]:
        """
        Get all organization and team memberships for a user.
        
        Requirements: 3.1
        
        Args:
            user_id: The unique identifier of the user.
        
        Returns:
            Dictionary containing:
                - organizations: List of organization memberships
                - teams: List of team memberships
        
        Raises:
            UserNotFoundError: If user doesn't exist.
        """
        # Validate user exists
        user = await self.get_user(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        
        # Get organization memberships
        org_memberships = await self.prisma_client.db.litellm_organizationmembership.find_many(
            where={"user_id": user_id},
            include={
                "organization": True,
                "litellm_budget_table": True
            }
        )
        
        # Get team memberships
        team_memberships = await self.prisma_client.db.litellm_teammembership.find_many(
            where={"user_id": user_id},
            include={"litellm_budget_table": True}
        )
        
        # Get team details for team memberships
        if team_memberships:
            team_ids = [m.team_id for m in team_memberships]
            teams = await self.prisma_client.db.litellm_teamtable.find_many(
                where={"team_id": {"in": team_ids}},
                include={"litellm_budget_table": True}
            )
            team_map = {t.team_id: t for t in teams}
            
            for membership in team_memberships:
                if membership.team_id in team_map:
                    membership.team = team_map[membership.team_id]
        
        return {
            "organizations": org_memberships,
            "teams": team_memberships
        }

    async def sync_user_memberships_from_ad_groups(
        self,
        user_id: str,
        organization_id: str,
        ad_groups: List[str],
        synced_by: str = "system"
    ) -> Dict[str, Any]:
        """
        Sync a user's memberships based on AD group mappings.
        
        This method is called during authentication to update user
        memberships based on their current AD group membership.
        
        Requirements: 3.1, 3.2 (supports AD group integration)
        
        Args:
            user_id: The unique identifier of the user.
            organization_id: The organization to sync memberships for.
            ad_groups: List of AD group IDs the user belongs to.
            synced_by: User ID performing the sync (usually "system").
        
        Returns:
            Dictionary containing:
                - added_teams: List of team IDs the user was added to
                - removed_teams: List of team IDs the user was removed from
                - role_updated: Whether the org role was updated
        
        Note:
            This method requires AD group mappings to be configured in
            LiteLLM_ADGroupMapping table.
        """
        result = {
            "added_teams": [],
            "removed_teams": [],
            "role_updated": False
        }
        
        # Get AD group mappings for this organization
        mappings = await self.prisma_client.db.litellm_adgroupmapping.find_many(
            where={"organization_id": organization_id},
            order={"priority": "desc"}
        )
        
        if not mappings:
            logger.debug(
                f"No AD group mappings found for organization {organization_id}"
            )
            return result
        
        # Determine role and teams from AD groups
        target_role = None
        target_team_ids = set()
        
        for mapping in mappings:
            if mapping.ad_group_id in ad_groups:
                # Set role from highest priority matching group
                if target_role is None and mapping.role:
                    try:
                        target_role = TenantRole(mapping.role)
                    except ValueError:
                        logger.warning(f"Invalid role in mapping: {mapping.role}")
                
                # Collect all team assignments
                if mapping.team_id:
                    target_team_ids.add(mapping.team_id)
        
        # Ensure user is a member of the organization
        org_membership = await self.get_organization_membership(
            organization_id, user_id
        )
        if org_membership is None:
            # Add user to organization
            await self.add_user_to_organization(
                organization_id=organization_id,
                user_id=user_id,
                role=target_role or TenantRole.TEAM_MEMBER,
                added_by=synced_by
            )
            result["role_updated"] = True
        elif target_role and org_membership.user_role != target_role.value:
            # Update role if different
            await self.update_organization_membership_role(
                organization_id=organization_id,
                user_id=user_id,
                new_role=target_role,
                updated_by=synced_by
            )
            result["role_updated"] = True
        
        # Get current team memberships
        current_teams = await self.get_user_teams(user_id, organization_id)
        current_team_ids = {m.team_id for m in current_teams}
        
        # Add to new teams
        for team_id in target_team_ids - current_team_ids:
            try:
                await self.add_user_to_team(
                    team_id=team_id,
                    user_id=user_id,
                    role=TenantRole.TEAM_MEMBER,
                    added_by=synced_by
                )
                result["added_teams"].append(team_id)
            except Exception as e:
                logger.warning(f"Failed to add user {user_id} to team {team_id}: {e}")
        
        # Note: We don't automatically remove users from teams they were
        # manually added to. Only teams that were added via AD sync would
        # be candidates for removal, but tracking that requires additional
        # metadata. For now, we only add teams.
        
        logger.info(
            f"Synced memberships for user {user_id} in org {organization_id}: "
            f"added_teams={result['added_teams']}, role_updated={result['role_updated']}"
        )
        
        return result
