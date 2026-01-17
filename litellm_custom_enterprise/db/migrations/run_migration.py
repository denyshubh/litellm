"""
Database Migration Runner for LiteLLM Custom Enterprise

This module provides utilities for running database migrations for the
enterprise schema extensions. It supports:
- Idempotent execution (can be run multiple times safely)
- Rollback capability
- Migration tracking
- Existing data preservation

Requirements: 21.4, 21.5, 21.6
"""

import os
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple

logger = logging.getLogger(__name__)


class MigrationError(Exception):
    """Exception raised when a migration fails."""
    
    def __init__(self, message: str, migration_name: Optional[str] = None):
        self.migration_name = migration_name
        super().__init__(message)


class MigrationRunner:
    """
    Handles database migrations for enterprise schema extensions.
    
    This class provides methods to:
    - Run forward migrations
    - Rollback migrations
    - Check migration status
    - Validate migration files
    
    All migrations are idempotent and preserve existing data.
    
    Example usage:
        ```python
        from litellm_custom_enterprise.db.migrations import MigrationRunner
        
        # Using async database connection
        runner = MigrationRunner(db_connection)
        await runner.run_all_migrations()
        
        # Or run a specific migration
        await runner.run_migration("001_initial_enterprise_schema")
        
        # Rollback if needed
        await runner.rollback_migration("001_initial_enterprise_schema")
        ```
    """
    
    # Directory containing migration SQL files
    MIGRATIONS_DIR = Path(__file__).parent
    
    # Migration tracking table name
    MIGRATIONS_TABLE = "_LiteLLM_EnterpriseMigrations"
    
    def __init__(self, db_connection: Any):
        """
        Initialize the migration runner.
        
        Args:
            db_connection: Database connection object that supports execute() method.
                          Can be a Prisma client, asyncpg connection, or similar.
        """
        self.db = db_connection
        self._migrations_cache: Optional[List[str]] = None
    
    def _get_migration_files(self) -> List[Tuple[str, Path]]:
        """
        Get all migration SQL files in order.
        
        Returns:
            List of tuples (migration_name, file_path) sorted by name.
        """
        migration_files = []
        
        for file_path in self.MIGRATIONS_DIR.glob("*.sql"):
            # Skip rollback files
            if "_rollback" in file_path.name:
                continue
            
            migration_name = file_path.stem
            migration_files.append((migration_name, file_path))
        
        # Sort by migration name (assumes naming convention like 001_, 002_, etc.)
        migration_files.sort(key=lambda x: x[0])
        
        return migration_files
    
    def _get_rollback_file(self, migration_name: str) -> Optional[Path]:
        """
        Get the rollback file for a migration.
        
        Args:
            migration_name: Name of the migration (e.g., "001_initial_enterprise_schema")
            
        Returns:
            Path to rollback file if it exists, None otherwise.
        """
        # Extract the migration number prefix
        parts = migration_name.split("_", 1)
        if len(parts) >= 1:
            prefix = parts[0]
            rollback_path = self.MIGRATIONS_DIR / f"{prefix}_rollback.sql"
            if rollback_path.exists():
                return rollback_path
        
        return None
    
    def _calculate_checksum(self, file_path: Path) -> str:
        """
        Calculate MD5 checksum of a migration file.
        
        Args:
            file_path: Path to the migration file.
            
        Returns:
            MD5 checksum as hex string.
        """
        with open(file_path, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    
    def _read_sql_file(self, file_path: Path) -> str:
        """
        Read SQL content from a file.
        
        Args:
            file_path: Path to the SQL file.
            
        Returns:
            SQL content as string.
        """
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    
    async def _ensure_migrations_table(self) -> None:
        """
        Ensure the migrations tracking table exists.
        
        This is idempotent and safe to call multiple times.
        """
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS "_LiteLLM_EnterpriseMigrations" (
            "id" TEXT NOT NULL,
            "migration_name" TEXT NOT NULL,
            "applied_at" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
            "checksum" TEXT,
            CONSTRAINT "_LiteLLM_EnterpriseMigrations_pkey" PRIMARY KEY ("id")
        );
        
        CREATE UNIQUE INDEX IF NOT EXISTS "_LiteLLM_EnterpriseMigrations_migration_name_key" 
            ON "_LiteLLM_EnterpriseMigrations"("migration_name");
        """
        
        await self._execute_sql(create_table_sql)
    
    async def _execute_sql(self, sql: str) -> None:
        """
        Execute SQL against the database.
        
        Args:
            sql: SQL statement(s) to execute.
            
        Raises:
            MigrationError: If execution fails.
        """
        try:
            # Handle different database connection types
            if hasattr(self.db, "execute_raw"):
                # Prisma client
                await self.db.execute_raw(sql)
            elif hasattr(self.db, "execute"):
                # asyncpg or similar
                await self.db.execute(sql)
            elif hasattr(self.db, "executescript"):
                # sqlite3 (sync)
                self.db.executescript(sql)
            else:
                raise MigrationError(
                    f"Unsupported database connection type: {type(self.db)}"
                )
        except Exception as e:
            raise MigrationError(f"Failed to execute SQL: {e}")
    
    async def _query_sql(self, sql: str) -> List[Dict[str, Any]]:
        """
        Execute a query and return results.
        
        Args:
            sql: SQL query to execute.
            
        Returns:
            List of result rows as dictionaries.
        """
        try:
            if hasattr(self.db, "query_raw"):
                # Prisma client
                result = await self.db.query_raw(sql)
                return result
            elif hasattr(self.db, "fetch"):
                # asyncpg
                rows = await self.db.fetch(sql)
                return [dict(row) for row in rows]
            elif hasattr(self.db, "execute"):
                # sqlite3 (sync)
                cursor = self.db.execute(sql)
                columns = [desc[0] for desc in cursor.description]
                return [dict(zip(columns, row)) for row in cursor.fetchall()]
            else:
                raise MigrationError(
                    f"Unsupported database connection type: {type(self.db)}"
                )
        except Exception as e:
            raise MigrationError(f"Failed to query SQL: {e}")
    
    async def get_applied_migrations(self) -> List[str]:
        """
        Get list of migrations that have been applied.
        
        Returns:
            List of migration names that have been applied.
        """
        await self._ensure_migrations_table()
        
        try:
            sql = f'SELECT "migration_name" FROM "{self.MIGRATIONS_TABLE}" ORDER BY "migration_name"'
            results = await self._query_sql(sql)
            return [row["migration_name"] for row in results]
        except Exception:
            # Table might not exist yet
            return []
    
    async def get_pending_migrations(self) -> List[Tuple[str, Path]]:
        """
        Get list of migrations that have not been applied yet.
        
        Returns:
            List of tuples (migration_name, file_path) for pending migrations.
        """
        applied = set(await self.get_applied_migrations())
        all_migrations = self._get_migration_files()
        
        return [(name, path) for name, path in all_migrations if name not in applied]
    
    async def is_migration_applied(self, migration_name: str) -> bool:
        """
        Check if a specific migration has been applied.
        
        Args:
            migration_name: Name of the migration to check.
            
        Returns:
            True if migration has been applied, False otherwise.
        """
        applied = await self.get_applied_migrations()
        return migration_name in applied
    
    async def run_migration(self, migration_name: str) -> bool:
        """
        Run a specific migration.
        
        This method is idempotent - if the migration has already been applied,
        it will be skipped.
        
        Args:
            migration_name: Name of the migration to run.
            
        Returns:
            True if migration was applied, False if already applied.
            
        Raises:
            MigrationError: If migration file not found or execution fails.
        """
        # Check if already applied
        if await self.is_migration_applied(migration_name):
            logger.info(f"Migration {migration_name} already applied, skipping")
            return False
        
        # Find migration file
        migration_files = self._get_migration_files()
        migration_path = None
        
        for name, path in migration_files:
            if name == migration_name:
                migration_path = path
                break
        
        if migration_path is None:
            raise MigrationError(
                f"Migration file not found: {migration_name}",
                migration_name=migration_name
            )
        
        # Read and execute migration
        logger.info(f"Running migration: {migration_name}")
        sql = self._read_sql_file(migration_path)
        checksum = self._calculate_checksum(migration_path)
        
        try:
            await self._execute_sql(sql)
            logger.info(f"Migration {migration_name} completed successfully")
            return True
        except Exception as e:
            raise MigrationError(
                f"Migration {migration_name} failed: {e}",
                migration_name=migration_name
            )
    
    async def run_all_migrations(self) -> List[str]:
        """
        Run all pending migrations in order.
        
        Returns:
            List of migration names that were applied.
            
        Raises:
            MigrationError: If any migration fails.
        """
        await self._ensure_migrations_table()
        
        pending = await self.get_pending_migrations()
        applied = []
        
        for migration_name, migration_path in pending:
            if await self.run_migration(migration_name):
                applied.append(migration_name)
        
        if applied:
            logger.info(f"Applied {len(applied)} migration(s): {', '.join(applied)}")
        else:
            logger.info("No pending migrations to apply")
        
        return applied
    
    async def rollback_migration(self, migration_name: str) -> bool:
        """
        Rollback a specific migration.
        
        WARNING: This will delete data in the affected tables!
        
        Args:
            migration_name: Name of the migration to rollback.
            
        Returns:
            True if rollback was executed, False if migration wasn't applied.
            
        Raises:
            MigrationError: If rollback file not found or execution fails.
        """
        # Check if migration was applied
        if not await self.is_migration_applied(migration_name):
            logger.info(f"Migration {migration_name} not applied, nothing to rollback")
            return False
        
        # Find rollback file
        rollback_path = self._get_rollback_file(migration_name)
        
        if rollback_path is None:
            raise MigrationError(
                f"Rollback file not found for migration: {migration_name}",
                migration_name=migration_name
            )
        
        # Read and execute rollback
        logger.warning(f"Rolling back migration: {migration_name}")
        sql = self._read_sql_file(rollback_path)
        
        try:
            await self._execute_sql(sql)
            logger.info(f"Rollback of {migration_name} completed successfully")
            return True
        except Exception as e:
            raise MigrationError(
                f"Rollback of {migration_name} failed: {e}",
                migration_name=migration_name
            )
    
    async def get_migration_status(self) -> Dict[str, Any]:
        """
        Get the current migration status.
        
        Returns:
            Dictionary with migration status information.
        """
        applied = await self.get_applied_migrations()
        pending = await self.get_pending_migrations()
        
        return {
            "applied_count": len(applied),
            "pending_count": len(pending),
            "applied_migrations": applied,
            "pending_migrations": [name for name, _ in pending],
            "is_up_to_date": len(pending) == 0,
        }


# Convenience functions for direct usage

async def run_migrations(db_connection: Any) -> List[str]:
    """
    Run all pending migrations.
    
    This is a convenience function that creates a MigrationRunner
    and runs all pending migrations.
    
    Args:
        db_connection: Database connection object.
        
    Returns:
        List of migration names that were applied.
        
    Example:
        ```python
        from litellm_custom_enterprise.db.migrations import run_migrations
        
        # With Prisma client
        applied = await run_migrations(prisma_client.db)
        
        # With asyncpg connection
        applied = await run_migrations(asyncpg_connection)
        ```
    """
    runner = MigrationRunner(db_connection)
    return await runner.run_all_migrations()


async def rollback_migration(db_connection: Any, migration_name: str) -> bool:
    """
    Rollback a specific migration.
    
    WARNING: This will delete data in the affected tables!
    
    Args:
        db_connection: Database connection object.
        migration_name: Name of the migration to rollback.
        
    Returns:
        True if rollback was executed, False if migration wasn't applied.
        
    Example:
        ```python
        from litellm_custom_enterprise.db.migrations import rollback_migration
        
        # Rollback the initial schema migration
        await rollback_migration(prisma_client.db, "001_initial_enterprise_schema")
        ```
    """
    runner = MigrationRunner(db_connection)
    return await runner.rollback_migration(migration_name)


def get_migration_sql(migration_name: str) -> str:
    """
    Get the SQL content for a migration file.
    
    This is useful for manual inspection or execution.
    
    Args:
        migration_name: Name of the migration.
        
    Returns:
        SQL content as string.
        
    Raises:
        FileNotFoundError: If migration file not found.
    """
    migrations_dir = Path(__file__).parent
    migration_path = migrations_dir / f"{migration_name}.sql"
    
    if not migration_path.exists():
        raise FileNotFoundError(f"Migration file not found: {migration_name}")
    
    with open(migration_path, "r", encoding="utf-8") as f:
        return f.read()


def get_rollback_sql(migration_name: str) -> str:
    """
    Get the SQL content for a rollback file.
    
    This is useful for manual inspection or execution.
    
    Args:
        migration_name: Name of the migration.
        
    Returns:
        SQL content as string.
        
    Raises:
        FileNotFoundError: If rollback file not found.
    """
    migrations_dir = Path(__file__).parent
    
    # Extract the migration number prefix
    parts = migration_name.split("_", 1)
    if len(parts) >= 1:
        prefix = parts[0]
        rollback_path = migrations_dir / f"{prefix}_rollback.sql"
        
        if rollback_path.exists():
            with open(rollback_path, "r", encoding="utf-8") as f:
                return f.read()
    
    raise FileNotFoundError(f"Rollback file not found for migration: {migration_name}")
