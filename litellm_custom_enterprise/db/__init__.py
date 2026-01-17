"""
Database Module

Provides database schema extensions and migrations for enterprise features.

Components:
- Prisma schema extensions for enterprise tables
- Migration utilities
- Database client helpers

Requirements: 21.x
"""

from .migrations import (
    MigrationRunner,
    MigrationError,
    run_migrations,
    rollback_migration,
)
from .migrations.run_migration import (
    get_migration_sql,
    get_rollback_sql,
)

__all__ = [
    # Migration utilities
    "MigrationRunner",
    "MigrationError",
    "run_migrations",
    "rollback_migration",
    "get_migration_sql",
    "get_rollback_sql",
]


async def get_prisma_client():
    """
    Get the Prisma client for database operations.
    
    This function returns the Prisma client configured for the enterprise
    database schema. It should be used for all database operations.
    
    Returns:
        PrismaClient: Configured Prisma client instance.
        
    Note:
        This is a placeholder that should be configured based on the
        LiteLLM proxy's database configuration.
    """
    # Import here to avoid circular imports
    try:
        from litellm.proxy.utils import PrismaClient
        return PrismaClient
    except ImportError:
        raise ImportError(
            "PrismaClient not available. Ensure litellm proxy is installed."
        )
