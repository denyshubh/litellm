"""
RBAC Manager

Role-Based Access Control manager for permission checking
and resource access validation.

Requirements: 2.6, 3.2
"""

import logging
from typing import Any, Dict, Optional, Set

from litellm_custom_enterprise.types.auth import Permission, ROLE_PERMISSIONS
from litellm_custom_enterprise.types.multi_tenant import TenantContext, TenantRole

# Configure logging
logger = logging.getLogger(__name__)


class RBACManager:
    """
    Role-based access control manager.
    
    This class provides:
    - Permission checking based on role
    - Resource access validation
    - Permission enumeration for roles
    
    Requirements: 2.6, 3.2
    """
    
    def __init__(self, prisma_client: Optional[Any] = None):
        """
        Initialize the RBACManager.
        
        Args:
            prisma_client: Optional Prisma client for resource lookups.
        """
        self.prisma_client = prisma_client
    
    def has_permission(
        self,
        role: TenantRole,
        permission: Permission
    ) -> bool:
        """
        Check if a role has a specific permission.
        
        Args:
            role: The user's role.
            permission: The permission to check.
        
        Returns:
            True if the role has the permission, False otherwise.
        """
        role_perms = ROLE_PERMISSIONS.get(role, set())
        return permission in role_perms
    
    def get_permissions(self, role: TenantRole) -> Set[Permission]:
        """
        Get all permissions for a role.
        
        Args:
            role: The role to get permissions for.
        
        Returns:
            Set of permissions for the role.
        """
        return ROLE_PERMISSIONS.get(role, set()).copy()
    
    def check_permission(
        self,
        context: TenantContext,
        permission: Permission
    ) -> bool:
        """
        Check if a tenant context has a specific permission.
        
        Args:
            context: The tenant context.
            permission: The permission to check.
        
        Returns:
            True if the context has the permission.
        """
        return self.has_permission(context.role, permission)
    
    def require_permission(
        self,
        context: TenantContext,
        permission: Permission
    ) -> None:
        """
        Require a permission, raising if not present.
        
        Args:
            context: The tenant context.
            permission: The required permission.
        
        Raises:
            PermissionDeniedError: If permission is not present.
        """
        if not self.check_permission(context, permission):
            raise PermissionDeniedError(
                f"Permission {permission.value} required",
                permission=permission,
                role=context.role
            )
    
    async def check_resource_access(
        self,
        context: TenantContext,
        resource_type: str,
        resource_id: str,
        action: str
    ) -> bool:
        """
        Check if user can perform action on resource.
        
        This method validates:
        1. The user has the required permission for the action
        2. The resource belongs to the user's tenant
        3. For team resources, the user has team-level access
        
        Args:
            context: The tenant context.
            resource_type: Type of resource (organization, team, key, user).
            resource_id: The resource identifier.
            action: The action (read, write, delete, manage_members).
        
        Returns:
            True if access is allowed, False otherwise.
        """
        # Map action to permission
        permission = self._get_permission_for_action(resource_type, action)
        if permission is None:
            logger.warning(f"Unknown action {action} for resource {resource_type}")
            return False
        
        # Check role has permission
        if not self.has_permission(context.role, permission):
            return False
        
        # Validate resource belongs to tenant
        if self.prisma_client:
            return await self._validate_resource_ownership(
                context, resource_type, resource_id
            )
        
        return True
    
    def _get_permission_for_action(
        self,
        resource_type: str,
        action: str
    ) -> Optional[Permission]:
        """Map resource type and action to permission."""
        permission_map = {
            ("organization", "read"): Permission.ORG_READ,
            ("organization", "write"): Permission.ORG_WRITE,
            ("organization", "delete"): Permission.ORG_DELETE,
            ("organization", "manage_members"): Permission.ORG_MANAGE_MEMBERS,
            ("team", "read"): Permission.TEAM_READ,
            ("team", "write"): Permission.TEAM_WRITE,
            ("team", "delete"): Permission.TEAM_DELETE,
            ("team", "manage_members"): Permission.TEAM_MANAGE_MEMBERS,
            ("key", "create"): Permission.KEY_CREATE,
            ("key", "read"): Permission.KEY_READ,
            ("key", "delete"): Permission.KEY_DELETE,
            ("budget", "read"): Permission.BUDGET_READ,
            ("budget", "write"): Permission.BUDGET_WRITE,
            ("audit", "read"): Permission.AUDIT_READ,
            ("secret", "read"): Permission.SECRET_READ,
            ("secret", "write"): Permission.SECRET_WRITE,
        }
        return permission_map.get((resource_type, action))
    
    async def _validate_resource_ownership(
        self,
        context: TenantContext,
        resource_type: str,
        resource_id: str
    ) -> bool:
        """Validate that a resource belongs to the user's tenant."""
        try:
            if resource_type == "organization":
                return resource_id == context.organization_id
            
            elif resource_type == "team":
                team = await self.prisma_client.db.litellm_teamtable.find_unique(
                    where={"team_id": resource_id}
                )
                if team is None:
                    return False
                if team.organization_id != context.organization_id:
                    return False
                # Team members can only access their own team
                if context.role == TenantRole.TEAM_MEMBER:
                    return context.team_id == resource_id
                return True
            
            elif resource_type == "key":
                key = await self.prisma_client.db.litellm_verificationtoken.find_first(
                    where={"token": resource_id}
                )
                if key is None:
                    return False
                key_org = getattr(key, "org_id", None) or getattr(key, "organization_id", None)
                if key_org and key_org != context.organization_id:
                    return False
                # Team members can only access their team's keys
                if context.role == TenantRole.TEAM_MEMBER:
                    key_team = getattr(key, "team_id", None)
                    if key_team and context.team_id and key_team != context.team_id:
                        return False
                return True
            
            elif resource_type == "user":
                # Users can access their own info
                if resource_id == context.user_id:
                    return True
                # Admins can access users in their org
                if context.role in [TenantRole.ORG_ADMIN, TenantRole.TEAM_ADMIN]:
                    membership = await self.prisma_client.db.litellm_organizationmembership.find_first(
                        where={
                            "user_id": resource_id,
                            "organization_id": context.organization_id
                        }
                    )
                    return membership is not None
                return False
            
            return True
            
        except Exception as e:
            logger.exception(f"Failed to validate resource ownership: {e}")
            return False
    
    def can_manage_organization(self, context: TenantContext) -> bool:
        """Check if user can manage organization settings."""
        return context.role == TenantRole.ORG_ADMIN
    
    def can_manage_team(
        self,
        context: TenantContext,
        team_id: Optional[str] = None
    ) -> bool:
        """
        Check if user can manage a team.
        
        Args:
            context: The tenant context.
            team_id: The team ID (optional).
        
        Returns:
            True if user can manage the team.
        """
        if context.role == TenantRole.ORG_ADMIN:
            return True
        if context.role == TenantRole.TEAM_ADMIN:
            # Team admins can only manage their own team
            if team_id is None:
                return True
            return context.team_id == team_id
        return False
    
    def can_create_keys(self, context: TenantContext) -> bool:
        """Check if user can create API keys."""
        return self.has_permission(context.role, Permission.KEY_CREATE)
    
    def can_view_audit_logs(self, context: TenantContext) -> bool:
        """Check if user can view audit logs."""
        return self.has_permission(context.role, Permission.AUDIT_READ)
    
    def can_manage_secrets(self, context: TenantContext) -> bool:
        """Check if user can manage secrets."""
        return self.has_permission(context.role, Permission.SECRET_WRITE)
    
    def can_manage_budgets(self, context: TenantContext) -> bool:
        """Check if user can manage budgets."""
        return self.has_permission(context.role, Permission.BUDGET_WRITE)


class PermissionDeniedError(Exception):
    """Raised when a permission check fails."""
    
    def __init__(
        self,
        message: str,
        permission: Optional[Permission] = None,
        role: Optional[TenantRole] = None
    ):
        self.message = message
        self.permission = permission
        self.role = role
        super().__init__(message)
