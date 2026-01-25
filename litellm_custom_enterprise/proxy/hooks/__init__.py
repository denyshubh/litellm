"""
Custom Enterprise Hooks

This module provides hook implementations for the custom enterprise module.
Hooks extend CustomLogger to integrate with LiteLLM's callback system.
"""

from litellm_custom_enterprise.proxy.hooks.enterprise_hooks import (
    CustomEnterpriseHooks,
)

__all__ = ["CustomEnterpriseHooks"]
