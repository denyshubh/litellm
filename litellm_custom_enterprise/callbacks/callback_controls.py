"""
Custom Enterprise Callback Controls

This module provides functionality for dynamically disabling callbacks
via request headers (x-litellm-disable-callbacks) or request body
(litellm_disabled_callbacks).

This follows the pattern from the original BerriAI enterprise module
to ensure proper integration with LiteLLM's callback system.

PREMIUM FEATURE: Dynamic callback disabling requires premium_user to be True.
When premium_user is False, callbacks cannot be disabled dynamically and
a warning is logged when the feature is attempted to be used.

Requirements: 3.1, 3.2, 3.5, 3.6, 15.1, 15.2, 15.3
"""

from typing import List, Optional

import litellm
from litellm._logging import verbose_logger
from litellm.constants import X_LITELLM_DISABLE_CALLBACKS
from litellm.integrations.custom_logger import CustomLogger
from litellm.litellm_core_utils.llm_request_utils import (
    get_proxy_server_request_headers,
)
from litellm.proxy._types import CommonProxyErrors
from litellm.types.utils import StandardCallbackDynamicParams


class CustomCallbackControls:
    """
    Controls for dynamically disabling callbacks per request.
    
    PREMIUM FEATURE: This functionality requires premium_user to be True.
    When premium_user is False, callbacks cannot be disabled dynamically.
    
    This class provides static methods to:
    - Check if a callback should be disabled for a specific request
    - Parse disabled callbacks from headers or request body
    - Validate premium user status before allowing callback disabling
    
    Usage:
        # Check if a callback should be disabled
        is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
            callback="langfuse",
            litellm_params=litellm_params,
            standard_callback_dynamic_params=params
        )
        
    Requirements: 3.1, 3.2, 3.5, 3.6, 15.1, 15.2, 15.3
    """

    @staticmethod
    def is_callback_disabled_dynamically(
        callback: litellm.CALLBACK_TYPES,
        litellm_params: dict,
        standard_callback_dynamic_params: StandardCallbackDynamicParams,
    ) -> bool:
        """
        Check if a callback is disabled via the x-litellm-disable-callbacks header
        or via `litellm_disabled_callbacks` in standard_callback_dynamic_params.
        
        Args:
            callback: The callback to check (can be string, CustomLogger instance, or callable)
            litellm_params: Parameters containing proxy server request info
            standard_callback_dynamic_params: Dynamic parameters from the request body
            
        Returns:
            bool: True if the callback should be disabled, False otherwise
        """
        from litellm.litellm_core_utils.custom_logger_registry import (
            CustomLoggerRegistry,
        )

        try:
            disabled_callbacks = CustomCallbackControls.get_disabled_callbacks(
                litellm_params, standard_callback_dynamic_params
            )
            
            verbose_logger.debug(
                f"Dynamically disabled callbacks from {X_LITELLM_DISABLE_CALLBACKS}: {disabled_callbacks}"
            )
            verbose_logger.debug(
                f"Checking if {callback} is disabled via headers. "
                f"Disable callbacks from headers: {disabled_callbacks}"
            )
            
            if disabled_callbacks is not None:
                # Premium user check - must be done before allowing callback disabling
                if not CustomCallbackControls._should_allow_dynamic_callback_disabling():
                    return False
                
                # Check if callback is disabled by string name
                if isinstance(callback, str):
                    if callback.lower() in disabled_callbacks:
                        verbose_logger.debug(
                            f"Not logging to {callback} because it is disabled via "
                            f"{X_LITELLM_DISABLE_CALLBACKS}"
                        )
                        return True
                        
                # Check if callback is disabled by CustomLogger class type
                elif isinstance(callback, CustomLogger):
                    # Get the string name of the callback from the registry
                    callback_str = CustomLoggerRegistry.get_callback_str_from_class_type(
                        callback.__class__
                    )
                    if callback_str is not None and callback_str.lower() in disabled_callbacks:
                        verbose_logger.debug(
                            f"Not logging to {callback_str} because it is disabled via "
                            f"{X_LITELLM_DISABLE_CALLBACKS}"
                        )
                        return True
                        
            return False
            
        except Exception as e:
            verbose_logger.debug(
                f"Error checking disabled callbacks header: {str(e)}"
            )
            return False

    @staticmethod
    def get_disabled_callbacks(
        litellm_params: dict,
        standard_callback_dynamic_params: StandardCallbackDynamicParams,
    ) -> Optional[List[str]]:
        """
        Get the disabled callbacks from headers or request body.
        
        Checks in order:
        1. x-litellm-disable-callbacks header (comma-separated callback names)
        2. litellm_disabled_callbacks in request body
        
        Args:
            litellm_params: Parameters containing proxy server request info
            standard_callback_dynamic_params: Dynamic parameters from the request body
            
        Returns:
            Optional[List[str]]: List of disabled callback names (lowercase), or None
        """
        # Check if disabled via headers
        request_headers = get_proxy_server_request_headers(litellm_params)
        disabled_callbacks = request_headers.get(X_LITELLM_DISABLE_CALLBACKS, None)
        
        if disabled_callbacks is not None:
            # Parse comma-separated callback names, strip whitespace, convert to lowercase
            disabled_callbacks_set = set(
                [cb.strip().lower() for cb in disabled_callbacks.split(",")]
            )
            verbose_logger.debug(
                f"Callbacks disabled via header: {list(disabled_callbacks_set)}"
            )
            return list(disabled_callbacks_set)

        # Check if disabled via request body
        body_disabled = standard_callback_dynamic_params.get(
            "litellm_disabled_callbacks", None
        )
        if body_disabled is not None:
            verbose_logger.debug(
                f"Callbacks disabled via request body: {body_disabled}"
            )
            return body_disabled

        return None

    @staticmethod
    def _should_allow_dynamic_callback_disabling() -> bool:
        """
        Check if dynamic callback disabling is allowed.
        
        Requires:
        1. litellm.allow_dynamic_callback_disabling to be True
        2. premium_user to be True
        
        Returns:
            bool: True if dynamic callback disabling is allowed, False otherwise
        """
        import litellm
        from litellm.proxy.proxy_server import premium_user

        # Check if admin has disabled this feature
        if litellm.allow_dynamic_callback_disabling is not True:
            verbose_logger.debug(
                "Dynamic callback disabling is disabled by admin via "
                "litellm.allow_dynamic_callback_disabling"
            )
            return False

        # Check premium user status
        if premium_user:
            return True
            
        verbose_logger.warning(
            f"Disabling callbacks using request headers is an enterprise feature. "
            f"{CommonProxyErrors.not_premium_user.value}"
        )
        return False
