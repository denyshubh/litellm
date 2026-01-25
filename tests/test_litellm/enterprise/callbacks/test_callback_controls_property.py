"""
Property-Based Tests for Callback Controls

This module contains property-based tests for the CustomCallbackControls class,
validating that callback controls properly parse headers and request bodies,
and correctly identify callbacks for disabling.

Property 2: Callback Controls Header Parsing
*For any* request with x-litellm-disable-callbacks header containing comma-separated
callback names, the system should correctly parse the header and disable only the
specified callbacks when premium_user is True and litellm.allow_dynamic_callback_disabling is True.

Property 3: Callback Controls Request Body Parsing
*For any* request with litellm_disabled_callbacks in the request body, the system should
correctly parse the list and disable the specified callbacks with the same authorization
checks as header-based disabling.

Property 4: Callback Identification Consistency
*For any* callback (whether specified as string name or CustomLogger instance), the system
should consistently identify and disable it when it appears in the disabled callbacks list.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8**

Feature: enterprise-implementation-review, Property 2-4: Callback Controls
"""

import sys
import os
from typing import List, Optional
from unittest.mock import MagicMock, patch

import pytest
from hypothesis import given, settings, strategies as st, assume

# Add the litellm_custom_enterprise to the path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../..")))

from litellm.integrations.custom_logger import CustomLogger
from litellm.constants import X_LITELLM_DISABLE_CALLBACKS
from litellm_custom_enterprise.callbacks.callback_controls import CustomCallbackControls


# Strategy for generating valid callback names
callback_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"), whitelist_characters="-_"),
    min_size=1,
    max_size=30
).filter(lambda x: len(x.strip()) > 0)

# Strategy for generating lists of callback names
callback_list_strategy = st.lists(
    callback_name_strategy,
    min_size=1,
    max_size=10,
    unique=True
)


class MockCustomLogger(CustomLogger):
    """Mock CustomLogger for testing callback identification."""
    pass


class TestCallbackControlsHeaderParsing:
    """
    Property 2: Callback Controls Header Parsing
    
    Tests that the system correctly parses x-litellm-disable-callbacks header
    with various formats and whitespace patterns.
    """
    
    @given(
        callback_names=callback_list_strategy,
        premium_user=st.booleans(),
        allow_dynamic_disabling=st.booleans()
    )
    @settings(max_examples=100, deadline=None)
    def test_header_parsing_with_various_formats(
        self,
        callback_names: List[str],
        premium_user: bool,
        allow_dynamic_disabling: bool
    ):
        """
        Property 2: For any list of callback names in the header,
        the system should parse them correctly and disable callbacks
        only when premium_user and allow_dynamic_disabling are True.
        """
        # Create comma-separated header value with various whitespace
        header_value = ", ".join(callback_names)
        
        # Mock litellm_params with header
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        # Mock standard_callback_dynamic_params (empty for header test)
        standard_callback_dynamic_params = {}
        
        # Mock premium_user and allow_dynamic_callback_disabling
        with patch.object(
            CustomCallbackControls,
            '_should_allow_dynamic_callback_disabling',
            return_value=(premium_user and allow_dynamic_disabling)
        ):
            
            # Get disabled callbacks
            disabled = CustomCallbackControls.get_disabled_callbacks(
                litellm_params,
                standard_callback_dynamic_params
            )
            
            # Should parse the header correctly
            assert disabled is not None
            assert len(disabled) == len(callback_names)
            
            # All callback names should be in the disabled list (lowercase)
            for name in callback_names:
                assert name.lower() in disabled
            
            # Test each callback name
            for callback_name in callback_names:
                is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                    callback=callback_name,
                    litellm_params=litellm_params,
                    standard_callback_dynamic_params=standard_callback_dynamic_params
                )
                
                # Should be disabled only if premium_user and allow_dynamic_disabling are True
                if premium_user and allow_dynamic_disabling:
                    assert is_disabled, f"Callback {callback_name} should be disabled"
                else:
                    assert not is_disabled, f"Callback {callback_name} should not be disabled without premium access"
    
    @given(
        callback_names=callback_list_strategy,
        test_callback_name=callback_name_strategy
    )
    @settings(max_examples=100, deadline=None)
    def test_header_parsing_case_insensitive(
        self,
        callback_names: List[str],
        test_callback_name: str
    ):
        """
        Property 2: Callback name matching should be case-insensitive.
        """
        # Add test callback to the list with random case
        all_callbacks = callback_names + [test_callback_name]
        header_value = ", ".join(all_callbacks)
        
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        standard_callback_dynamic_params = {}
        
        with patch.object(CustomCallbackControls, "_should_allow_dynamic_callback_disabling", return_value=True):
            
            # Test with different cases
            for case_variant in [test_callback_name.upper(), test_callback_name.lower(), test_callback_name.title()]:
                is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                    callback=case_variant,
                    litellm_params=litellm_params,
                    standard_callback_dynamic_params=standard_callback_dynamic_params
                )
                
                assert is_disabled, f"Callback {case_variant} should be disabled (case-insensitive)"


class TestCallbackControlsRequestBodyParsing:
    """
    Property 3: Callback Controls Request Body Parsing
    
    Tests that the system correctly parses litellm_disabled_callbacks from
    request body with the same authorization checks as header-based disabling.
    """
    
    @given(
        callback_names=callback_list_strategy,
        premium_user=st.booleans(),
        allow_dynamic_disabling=st.booleans()
    )
    @settings(max_examples=100, deadline=None)
    def test_request_body_parsing(
        self,
        callback_names: List[str],
        premium_user: bool,
        allow_dynamic_disabling: bool
    ):
        """
        Property 3: For any list of callback names in the request body,
        the system should parse them correctly and apply the same
        authorization checks as header-based disabling.
        """
        # Mock litellm_params (no header)
        litellm_params = {
            "proxy_server_request": {
                "headers": {}
            }
        }
        
        # Mock standard_callback_dynamic_params with disabled callbacks
        standard_callback_dynamic_params = {
            "litellm_disabled_callbacks": callback_names
        }
        
        with patch.object(
            CustomCallbackControls,
            "_should_allow_dynamic_callback_disabling",
            return_value=(premium_user and allow_dynamic_disabling)
        ):
            
            # Get disabled callbacks
            disabled = CustomCallbackControls.get_disabled_callbacks(
                litellm_params,
                standard_callback_dynamic_params
            )
            
            # Should return the list from request body
            assert disabled == callback_names
            
            # Test each callback name
            for callback_name in callback_names:
                is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                    callback=callback_name,
                    litellm_params=litellm_params,
                    standard_callback_dynamic_params=standard_callback_dynamic_params
                )
                
                # Should be disabled only if premium_user and allow_dynamic_disabling are True
                if premium_user and allow_dynamic_disabling:
                    assert is_disabled, f"Callback {callback_name} should be disabled"
                else:
                    assert not is_disabled, f"Callback {callback_name} should not be disabled without premium access"
    
    @given(
        callback_names=callback_list_strategy
    )
    @settings(max_examples=100, deadline=None)
    def test_header_takes_precedence_over_body(
        self,
        callback_names: List[str]
    ):
        """
        Property 3: When both header and request body specify disabled callbacks,
        the header should take precedence.
        """
        assume(len(callback_names) >= 2)
        
        # Split callbacks between header and body
        header_callbacks = callback_names[:len(callback_names)//2]
        body_callbacks = callback_names[len(callback_names)//2:]
        
        header_value = ", ".join(header_callbacks)
        
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        standard_callback_dynamic_params = {
            "litellm_disabled_callbacks": body_callbacks
        }
        
        with patch.object(CustomCallbackControls, "_should_allow_dynamic_callback_disabling", return_value=True):
            
            # Get disabled callbacks
            disabled = CustomCallbackControls.get_disabled_callbacks(
                litellm_params,
                standard_callback_dynamic_params
            )
            
            # Should return header callbacks (header takes precedence)
            assert disabled is not None
            for name in header_callbacks:
                assert name.lower() in disabled
            
            # Header callbacks should be disabled
            for callback_name in header_callbacks:
                is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                    callback=callback_name,
                    litellm_params=litellm_params,
                    standard_callback_dynamic_params=standard_callback_dynamic_params
                )
                assert is_disabled, f"Header callback {callback_name} should be disabled"
            
            # Body callbacks should NOT be disabled (header takes precedence)
            for callback_name in body_callbacks:
                is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                    callback=callback_name,
                    litellm_params=litellm_params,
                    standard_callback_dynamic_params=standard_callback_dynamic_params
                )
                assert not is_disabled, f"Body callback {callback_name} should not be disabled (header takes precedence)"


class TestCallbackIdentificationConsistency:
    """
    Property 4: Callback Identification Consistency
    
    Tests that the system consistently identifies callbacks whether they are
    specified as string names or CustomLogger instances.
    """
    
    @given(
        callback_names=callback_list_strategy
    )
    @settings(max_examples=100, deadline=None)
    def test_string_callback_identification(
        self,
        callback_names: List[str]
    ):
        """
        Property 4: String-based callbacks should be identified correctly
        when they appear in the disabled callbacks list.
        """
        header_value = ", ".join(callback_names)
        
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        standard_callback_dynamic_params = {}
        
        with patch.object(CustomCallbackControls, "_should_allow_dynamic_callback_disabling", return_value=True):
            
            # Test each callback as a string
            for callback_name in callback_names:
                is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                    callback=callback_name,
                    litellm_params=litellm_params,
                    standard_callback_dynamic_params=standard_callback_dynamic_params
                )
                
                assert is_disabled, f"String callback {callback_name} should be disabled"
    
    @given(
        callback_name=callback_name_strategy
    )
    @settings(max_examples=100, deadline=None)
    def test_custom_logger_callback_identification(
        self,
        callback_name: str
    ):
        """
        Property 4: CustomLogger-based callbacks should be identified correctly
        when their class name appears in the disabled callbacks list.
        """
        header_value = callback_name
        
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        standard_callback_dynamic_params = {}
        
        # Create a mock CustomLogger instance
        mock_logger = MockCustomLogger()
        
        # Mock the registry to return our callback name
        with patch.object(CustomCallbackControls, "_should_allow_dynamic_callback_disabling", return_value=True), \
             patch("litellm.litellm_core_utils.custom_logger_registry.CustomLoggerRegistry.get_callback_str_from_class_type") as mock_registry:
            
            # Make registry return our callback name
            mock_registry.return_value = callback_name
            
            is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                callback=mock_logger,
                litellm_params=litellm_params,
                standard_callback_dynamic_params=standard_callback_dynamic_params
            )
            
            assert is_disabled, f"CustomLogger callback {callback_name} should be disabled"
            
            # Verify registry was called with the correct class
            mock_registry.assert_called_once_with(MockCustomLogger)
    
    @given(
        callback_name=callback_name_strategy
    )
    @settings(max_examples=100, deadline=None)
    def test_callback_not_in_registry(
        self,
        callback_name: str
    ):
        """
        Property 4: CustomLogger callbacks not in the registry should not be disabled
        even if a similar name is in the disabled list.
        """
        header_value = callback_name
        
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        standard_callback_dynamic_params = {}
        
        mock_logger = MockCustomLogger()
        
        # Mock the registry to return None (callback not registered)
        with patch.object(CustomCallbackControls, "_should_allow_dynamic_callback_disabling", return_value=True), \
             patch("litellm.litellm_core_utils.custom_logger_registry.CustomLoggerRegistry.get_callback_str_from_class_type") as mock_registry:
            
            mock_registry.return_value = None
            
            is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                callback=mock_logger,
                litellm_params=litellm_params,
                standard_callback_dynamic_params=standard_callback_dynamic_params
            )
            
            # Should not be disabled if not in registry
            assert not is_disabled, f"Unregistered CustomLogger should not be disabled"
    
    @given(
        callback_names=callback_list_strategy,
        test_callback=callback_name_strategy
    )
    @settings(max_examples=100, deadline=None)
    def test_consistency_between_string_and_logger(
        self,
        callback_names: List[str],
        test_callback: str
    ):
        """
        Property 4: A callback should be disabled consistently whether
        checked as a string or as a CustomLogger instance.
        """
        # Add test callback to the list
        all_callbacks = callback_names + [test_callback]
        header_value = ", ".join(all_callbacks)
        
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        standard_callback_dynamic_params = {}
        
        mock_logger = MockCustomLogger()
        
        with patch.object(CustomCallbackControls, "_should_allow_dynamic_callback_disabling", return_value=True), \
             patch("litellm.litellm_core_utils.custom_logger_registry.CustomLoggerRegistry.get_callback_str_from_class_type") as mock_registry:
            
            mock_registry.return_value = test_callback
            
            # Check as string
            is_disabled_string = CustomCallbackControls.is_callback_disabled_dynamically(
                callback=test_callback,
                litellm_params=litellm_params,
                standard_callback_dynamic_params=standard_callback_dynamic_params
            )
            
            # Check as CustomLogger
            is_disabled_logger = CustomCallbackControls.is_callback_disabled_dynamically(
                callback=mock_logger,
                litellm_params=litellm_params,
                standard_callback_dynamic_params=standard_callback_dynamic_params
            )
            
            # Should be consistent
            assert is_disabled_string == is_disabled_logger, \
                f"Callback {test_callback} should be disabled consistently as string and CustomLogger"
            assert is_disabled_string, f"Callback {test_callback} should be disabled"


class TestPremiumUserGating:
    """
    Tests for premium user gating of callback controls.
    
    Validates that callback disabling requires premium_user and
    allow_dynamic_callback_disabling to be True.
    """
    
    @given(
        callback_names=callback_list_strategy,
        premium_user=st.booleans(),
        allow_dynamic_disabling=st.booleans()
    )
    @settings(max_examples=100, deadline=None)
    def test_premium_user_gating(
        self,
        callback_names: List[str],
        premium_user: bool,
        allow_dynamic_disabling: bool
    ):
        """
        Test that callback disabling is gated by premium_user and
        allow_dynamic_callback_disabling settings.
        """
        header_value = ", ".join(callback_names)
        
        litellm_params = {
            "proxy_server_request": {
                "headers": {
                    X_LITELLM_DISABLE_CALLBACKS: header_value
                }
            }
        }
        
        standard_callback_dynamic_params = {}
        
        with patch.object(
            CustomCallbackControls,
            "_should_allow_dynamic_callback_disabling",
            return_value=(premium_user and allow_dynamic_disabling)
        ):
            
            for callback_name in callback_names:
                is_disabled = CustomCallbackControls.is_callback_disabled_dynamically(
                    callback=callback_name,
                    litellm_params=litellm_params,
                    standard_callback_dynamic_params=standard_callback_dynamic_params
                )
                
                # Should only be disabled if BOTH premium_user and allow_dynamic_disabling are True
                expected_disabled = premium_user and allow_dynamic_disabling
                assert is_disabled == expected_disabled, \
                    f"Callback {callback_name} disabled={is_disabled}, expected={expected_disabled} " \
                    f"(premium_user={premium_user}, allow_dynamic_disabling={allow_dynamic_disabling})"
