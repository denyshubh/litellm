"""
AD Group Mapper

Maps Azure AD groups to internal roles and team assignments,
supporting automatic membership synchronization on authentication.

Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7
"""

import fnmatch
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from litellm_custom_enterprise.types.auth import ADGroupMapping
from litellm_custom_enterprise.types.multi_tenant import TenantRole

# Configure logging
logger = logging.getLogger(__name__)


class ADGroupMapper:
    """
    Maps Azure AD groups to internal roles and teams.
    
    This class handles:
    - Extracting group membership claims from Entra ID tokens
    - Mapping AD group IDs to internal organization roles
    - Mapping AD group IDs to team memberships
    - Supporting wildcard/pattern-based group matching
    - Automatic membership synchronization on authentication
    
    Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7
    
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
        Initialize the ADGroupMapper.
        
        Args:
            prisma_client: The Prisma client for database operations.
            audit_logger: Optional audit logger for recording operations.
        """
        self.prisma_client = prisma_client
        self.audit_logger = audit_logger
        
        # Cache for group mappings per organization
        self._mapping_cache: Dict[str, Tuple[List[ADGroupMapping], float]] = {}
        self._cache_ttl: int = 300  # 5 minutes
    
    async def get_organization_mappings(
        self,
        organization_id: str,
        use_cache: bool = True
    ) -> List[ADGroupMapping]:
        """
        Get AD group mappings for an organization.
        
        Requirements: 6.5
        
        Args:
            organization_id: The organization ID.
            use_cache: Whether to use cached mappings.
        
        Returns:
            List of ADGroupMapping objects sorted by priority (descending).
        """
        import time
        
        # Check cache
        if use_cache and organization_id in self._mapping_cache:
            mappings, cached_at = self._mapping_cache[organization_id]
            if time.time() - cached_at < self._cache_ttl:
                return mappings
        
        # Fetch from database
        try:
            db_mappings = await self.prisma_client.db.litellm_adgroupmapping.find_many(
                where={"organization_id": organization_id},
                order={"priority": "desc"}
            )
            
            mappings = [
                ADGroupMapping(
                    ad_group_id=m.ad_group_id,
                    organization_id=m.organization_id,
                    role=m.role,
                    team_id=m.team_id,
                    priority=m.priority or 0,
                    is_pattern=self._is_pattern(m.ad_group_id)
                )
                for m in db_mappings
            ]
            
            # Cache the mappings
            self._mapping_cache[organization_id] = (mappings, time.time())
            
            return mappings
            
        except Exception as e:
            logger.warning(f"Failed to fetch AD group mappings: {e}")
            return []
    
    def _is_pattern(self, group_id: str) -> bool:
        """Check if a group ID is a wildcard pattern."""
        return "*" in group_id or "?" in group_id
    
    def _matches_pattern(self, group_id: str, pattern: str) -> bool:
        """
        Check if a group ID matches a wildcard pattern.
        
        Requirements: 6.6
        
        Args:
            group_id: The actual AD group ID.
            pattern: The pattern to match against (supports * and ?).
        
        Returns:
            True if the group ID matches the pattern.
        """
        # Use fnmatch for glob-style matching
        return fnmatch.fnmatch(group_id, pattern)
    
    def _find_matching_mappings(
        self,
        ad_groups: List[str],
        mappings: List[ADGroupMapping]
    ) -> List[ADGroupMapping]:
        """
        Find all mappings that match the given AD groups.
        
        Args:
            ad_groups: List of AD group IDs from the token.
            mappings: List of configured mappings.
        
        Returns:
            List of matching mappings sorted by priority.
        """
        matches = []
        
        for mapping in mappings:
            if mapping.is_pattern:
                # Pattern matching (Requirement 6.6)
                for group_id in ad_groups:
                    if self._matches_pattern(group_id, mapping.ad_group_id):
                        matches.append(mapping)
                        break
            else:
                # Exact match
                if mapping.ad_group_id in ad_groups:
                    matches.append(mapping)
        
        # Sort by priority (highest first)
        return sorted(matches, key=lambda m: m.priority, reverse=True)
    
    async def get_role_for_groups(
        self,
        organization_id: str,
        ad_groups: List[str]
    ) -> Optional[TenantRole]:
        """
        Determine role based on AD group membership.
        
        Requirements: 6.1, 6.2, 6.4
        
        Args:
            organization_id: The organization ID.
            ad_groups: List of AD group IDs from the token.
        
        Returns:
            The highest-priority matching role, or None if no match.
        """
        if not ad_groups:
            return None
        
        mappings = await self.get_organization_mappings(organization_id)
        matching = self._find_matching_mappings(ad_groups, mappings)
        
        # Find the highest-priority mapping with a role
        for mapping in matching:
            if mapping.role:
                try:
                    return TenantRole(mapping.role)
                except ValueError:
                    logger.warning(f"Invalid role in mapping: {mapping.role}")
                    continue
        
        return None
    
    async def get_teams_for_groups(
        self,
        organization_id: str,
        ad_groups: List[str]
    ) -> List[str]:
        """
        Get team IDs based on AD group membership.
        
        Requirements: 6.3
        
        Args:
            organization_id: The organization ID.
            ad_groups: List of AD group IDs from the token.
        
        Returns:
            List of team IDs the user should be a member of.
        """
        if not ad_groups:
            return []
        
        mappings = await self.get_organization_mappings(organization_id)
        matching = self._find_matching_mappings(ad_groups, mappings)
        
        # Collect all team IDs from matching mappings
        team_ids: Set[str] = set()
        for mapping in matching:
            if mapping.team_id:
                team_ids.add(mapping.team_id)
        
        return list(team_ids)
    
    async def sync_user_memberships(
        self,
        user_id: str,
        organization_id: str,
        ad_groups: List[str],
        sync_role: bool = True,
        sync_teams: bool = True
    ) -> Dict[str, Any]:
        """
        Sync user's memberships based on AD groups.
        
        Requirements: 6.4, 6.7
        
        This method:
        1. Determines the user's role from AD groups
        2. Determines team memberships from AD groups
        3. Updates organization membership with the role
        4. Adds/removes team memberships as needed
        
        Args:
            user_id: The user ID.
            organization_id: The organization ID.
            ad_groups: List of AD group IDs from the token.
            sync_role: Whether to sync the organization role.
            sync_teams: Whether to sync team memberships.
        
        Returns:
            Dict with sync results (role, teams_added, teams_removed).
        """
        result = {
            "user_id": user_id,
            "organization_id": organization_id,
            "role": None,
            "teams_added": [],
            "teams_removed": [],
            "errors": []
        }
        
        try:
            # Get role from AD groups
            if sync_role:
                role = await self.get_role_for_groups(organization_id, ad_groups)
                if role:
                    result["role"] = role.value
                    await self._update_organization_membership_role(
                        user_id, organization_id, role
                    )
            
            # Get teams from AD groups
            if sync_teams:
                target_teams = await self.get_teams_for_groups(organization_id, ad_groups)
                current_teams = await self._get_user_team_memberships(
                    user_id, organization_id
                )
                
                # Calculate changes
                teams_to_add = set(target_teams) - set(current_teams)
                teams_to_remove = set(current_teams) - set(target_teams)
                
                # Add new team memberships
                for team_id in teams_to_add:
                    try:
                        await self._add_team_membership(user_id, team_id)
                        result["teams_added"].append(team_id)
                    except Exception as e:
                        result["errors"].append(f"Failed to add team {team_id}: {e}")
                
                # Remove old team memberships
                for team_id in teams_to_remove:
                    try:
                        await self._remove_team_membership(user_id, team_id)
                        result["teams_removed"].append(team_id)
                    except Exception as e:
                        result["errors"].append(f"Failed to remove team {team_id}: {e}")
            
            # Log the sync operation
            if self.audit_logger:
                try:
                    await self.audit_logger.log(
                        action="update",
                        actor_id="system",
                        actor_type="system",
                        resource_type="user_membership",
                        resource_id=user_id,
                        organization_id=organization_id,
                        metadata={
                            "sync_type": "ad_group_sync",
                            "ad_groups": ad_groups,
                            "role": result["role"],
                            "teams_added": result["teams_added"],
                            "teams_removed": result["teams_removed"]
                        }
                    )
                except Exception as e:
                    logger.warning(f"Failed to log AD group sync: {e}")
            
            return result
            
        except Exception as e:
            logger.exception(f"Failed to sync user memberships: {e}")
            result["errors"].append(str(e))
            return result
    
    async def _update_organization_membership_role(
        self,
        user_id: str,
        organization_id: str,
        role: TenantRole
    ) -> None:
        """Update user's role in organization membership."""
        try:
            # Check if membership exists
            membership = await self.prisma_client.db.litellm_organizationmembership.find_first(
                where={
                    "user_id": user_id,
                    "organization_id": organization_id
                }
            )
            
            if membership:
                # Update existing membership
                await self.prisma_client.db.litellm_organizationmembership.update(
                    where={"id": membership.id},
                    data={"user_role": role.value}
                )
            else:
                # Create new membership
                await self.prisma_client.db.litellm_organizationmembership.create(
                    data={
                        "user_id": user_id,
                        "organization_id": organization_id,
                        "user_role": role.value
                    }
                )
                
        except Exception as e:
            logger.exception(f"Failed to update organization membership role: {e}")
            raise
    
    async def _get_user_team_memberships(
        self,
        user_id: str,
        organization_id: str
    ) -> List[str]:
        """Get user's current team memberships in an organization."""
        try:
            memberships = await self.prisma_client.db.litellm_teammembership.find_many(
                where={"user_id": user_id},
                include={"team": True}
            )
            
            # Filter to teams in the specified organization
            team_ids = []
            for m in memberships:
                if hasattr(m, "team") and m.team:
                    if m.team.organization_id == organization_id:
                        team_ids.append(m.team.team_id)
            
            return team_ids
            
        except Exception as e:
            logger.warning(f"Failed to get user team memberships: {e}")
            return []
    
    async def _add_team_membership(self, user_id: str, team_id: str) -> None:
        """Add user to a team."""
        try:
            # Check if membership already exists
            existing = await self.prisma_client.db.litellm_teammembership.find_first(
                where={
                    "user_id": user_id,
                    "team_id": team_id
                }
            )
            
            if not existing:
                await self.prisma_client.db.litellm_teammembership.create(
                    data={
                        "user_id": user_id,
                        "team_id": team_id
                    }
                )
                logger.info(f"Added user {user_id} to team {team_id}")
                
        except Exception as e:
            logger.exception(f"Failed to add team membership: {e}")
            raise
    
    async def _remove_team_membership(self, user_id: str, team_id: str) -> None:
        """Remove user from a team."""
        try:
            await self.prisma_client.db.litellm_teammembership.delete_many(
                where={
                    "user_id": user_id,
                    "team_id": team_id
                }
            )
            logger.info(f"Removed user {user_id} from team {team_id}")
            
        except Exception as e:
            logger.exception(f"Failed to remove team membership: {e}")
            raise
    
    # ========================================================================
    # Mapping Management Methods
    # ========================================================================
    
    async def create_mapping(
        self,
        organization_id: str,
        ad_group_id: str,
        role: Optional[str] = None,
        team_id: Optional[str] = None,
        priority: int = 0,
        created_by: str = "system"
    ) -> ADGroupMapping:
        """
        Create a new AD group mapping.
        
        Requirements: 6.5
        
        Args:
            organization_id: The organization ID.
            ad_group_id: The AD group ID or pattern.
            role: The role to assign (optional).
            team_id: The team to assign (optional).
            priority: Priority for conflict resolution.
            created_by: User creating the mapping.
        
        Returns:
            The created ADGroupMapping.
        """
        try:
            mapping = await self.prisma_client.db.litellm_adgroupmapping.create(
                data={
                    "organization_id": organization_id,
                    "ad_group_id": ad_group_id,
                    "role": role,
                    "team_id": team_id,
                    "priority": priority
                }
            )
            
            # Invalidate cache
            self._mapping_cache.pop(organization_id, None)
            
            # Log audit entry
            if self.audit_logger:
                await self.audit_logger.log(
                    action="create",
                    actor_id=created_by,
                    actor_type="user",
                    resource_type="ad_group_mapping",
                    resource_id=mapping.id,
                    organization_id=organization_id,
                    after_value={
                        "ad_group_id": ad_group_id,
                        "role": role,
                        "team_id": team_id,
                        "priority": priority
                    }
                )
            
            return ADGroupMapping(
                ad_group_id=mapping.ad_group_id,
                organization_id=mapping.organization_id,
                role=mapping.role,
                team_id=mapping.team_id,
                priority=mapping.priority or 0,
                is_pattern=self._is_pattern(mapping.ad_group_id)
            )
            
        except Exception as e:
            logger.exception(f"Failed to create AD group mapping: {e}")
            raise
    
    async def delete_mapping(
        self,
        organization_id: str,
        ad_group_id: str,
        deleted_by: str = "system"
    ) -> None:
        """
        Delete an AD group mapping.
        
        Args:
            organization_id: The organization ID.
            ad_group_id: The AD group ID or pattern.
            deleted_by: User deleting the mapping.
        """
        try:
            await self.prisma_client.db.litellm_adgroupmapping.delete_many(
                where={
                    "organization_id": organization_id,
                    "ad_group_id": ad_group_id
                }
            )
            
            # Invalidate cache
            self._mapping_cache.pop(organization_id, None)
            
            # Log audit entry
            if self.audit_logger:
                await self.audit_logger.log(
                    action="delete",
                    actor_id=deleted_by,
                    actor_type="user",
                    resource_type="ad_group_mapping",
                    resource_id=ad_group_id,
                    organization_id=organization_id,
                    before_value={"ad_group_id": ad_group_id}
                )
                
        except Exception as e:
            logger.exception(f"Failed to delete AD group mapping: {e}")
            raise
    
    async def list_mappings(
        self,
        organization_id: str
    ) -> List[ADGroupMapping]:
        """
        List all AD group mappings for an organization.
        
        Args:
            organization_id: The organization ID.
        
        Returns:
            List of ADGroupMapping objects.
        """
        return await self.get_organization_mappings(organization_id, use_cache=False)
    
    def invalidate_cache(self, organization_id: Optional[str] = None) -> None:
        """
        Invalidate the mapping cache.
        
        Args:
            organization_id: Specific org to invalidate, or None for all.
        """
        if organization_id:
            self._mapping_cache.pop(organization_id, None)
        else:
            self._mapping_cache.clear()
