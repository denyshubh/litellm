"""
Database Migrations Module

Provides migration utilities for enterprise database schema.

Components:
- run_migration.py: Main migration runner script
- SQL migration files: Schema changes

Requirements: 21.4, 21.5, 21.6
"""

from .run_migration import (
    MigrationRunner,
    MigrationError,
    run_migrations,
    rollback_migration,
)

__all__ = [
    "MigrationRunner",
    "MigrationError",
    "run_migrations",
    "rollback_migration",
]
