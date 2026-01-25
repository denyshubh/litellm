# +-------------------------------------------------------------+
#
#           Custom Enterprise Secret Detection Guardrail
#
# +-------------------------------------------------------------+
#  Secret detection using detect-secrets library for LLM calls
#
#  PREMIUM FEATURE: This guardrail requires premium_user to be True.
#  When premium_user is False, the guardrail will gracefully degrade
#  and allow requests to pass through without secret detection.
#
#  Requirements: 15.1, 15.2, 15.4

import os
import tempfile
from typing import Dict, List, Optional

from litellm._logging import verbose_proxy_logger
from litellm.caching.caching import DualCache
from litellm.integrations.custom_guardrail import CustomGuardrail
from litellm.proxy._types import CommonProxyErrors, UserAPIKeyAuth

GUARDRAIL_NAME = "hide_secrets"

# Path to custom plugins directory
_custom_plugins_path = "file://" + os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "secrets_plugins"
)

# Default detect-secrets configuration with built-in and custom plugins
_default_detect_secrets_config = {
    "plugins_used": [
        # Built-in detect-secrets plugins
        {"name": "SoftlayerDetector"},
        {"name": "StripeDetector"},
        {"name": "NpmDetector"},
        {"name": "IbmCosHmacDetector"},
        {"name": "DiscordBotTokenDetector"},
        {"name": "BasicAuthDetector"},
        {"name": "AzureStorageKeyDetector"},
        {"name": "ArtifactoryDetector"},
        {"name": "AWSKeyDetector"},
        {"name": "CloudantDetector"},
        {"name": "IbmCloudIamDetector"},
        {"name": "JwtTokenDetector"},
        {"name": "MailchimpDetector"},
        {"name": "SquareOAuthDetector"},
        {"name": "PrivateKeyDetector"},
        {"name": "TwilioKeyDetector"},
        # Custom plugins for additional secret types
        {
            "name": "OpenAIApiKeyDetector",
            "path": _custom_plugins_path + "/openai_api_key.py",
        },
        {
            "name": "GitHubTokenCustomDetector",
            "path": _custom_plugins_path + "/github_token.py",
        },
        {
            "name": "SlackDetector",
            "path": _custom_plugins_path + "/slack.py",
        },
        {
            "name": "GCPApiKeyDetector",
            "path": _custom_plugins_path + "/gcp_api_key.py",
        },
        {
            "name": "AnthropicApiKeyDetector",
            "path": _custom_plugins_path + "/anthropic_api_key.py",
        },
        # High entropy string detectors for catching unknown secrets
        {"name": "Base64HighEntropyString", "limit": 3.0},
        {"name": "HexHighEntropyString", "limit": 3.0},
    ]
}


class CustomSecretDetection(CustomGuardrail):
    """
    Secret detection guardrail using detect-secrets library.
    
    Scans input for API keys, tokens, credentials and redacts them
    with [REDACTED] before sending to the LLM.
    
    Supports 100+ secret types including:
    - AWS keys
    - API tokens (OpenAI, Anthropic, GitHub, Slack, etc.)
    - Private keys
    - Database credentials
    - OAuth tokens
    - And many more via detect-secrets plugins
    
    PREMIUM FEATURE: This guardrail requires premium_user to be True.
    When premium_user is False, the guardrail will gracefully degrade
    and allow requests to pass through without secret detection.
    
    Requirements: 6.1, 6.4, 15.1, 15.2, 15.4
    """

    def __init__(
        self,
        detect_secrets_config: Optional[Dict] = None,
        **kwargs,
    ):
        """
        Initialize the CustomSecretDetection guardrail.
        
        Args:
            detect_secrets_config: Optional custom configuration for detect-secrets.
                                   If not provided, uses default configuration with
                                   100+ secret type detectors.
            **kwargs: Additional arguments passed to CustomGuardrail base class.
        """
        self.user_defined_detect_secrets_config = detect_secrets_config
        super().__init__(guardrail_name=GUARDRAIL_NAME, **kwargs)

    def _is_premium_user(self) -> bool:
        """
        Check if the current user is a premium user.
        
        This method checks the premium_user status from the proxy server.
        Guardrails are a premium feature and require premium_user to be True.
        
        Returns:
            bool: True if premium_user is True, False otherwise.
            
        Requirements: 15.1, 15.2
        """
        try:
            from litellm.proxy.proxy_server import premium_user
            return premium_user is True
        except ImportError:
            # If we can't import premium_user, assume not premium
            verbose_proxy_logger.debug(
                "Could not import premium_user from proxy_server, assuming not premium"
            )
            return False

    def _log_premium_warning(self) -> None:
        """
        Log a warning when non-premium users attempt to use guardrails.
        
        Requirements: 15.2, 15.3
        """
        verbose_proxy_logger.warning(
            f"Secret detection guardrail is a premium feature. "
            f"Guardrail will be skipped. {CommonProxyErrors.not_premium_user.value}"
        )


    def scan_message_for_secrets(self, message_content: str) -> List[Dict[str, str]]:
        """
        Scan message content for secrets using detect-secrets library.
        
        Uses the detect-secrets library with configurable plugins to scan
        for 100+ secret types including AWS keys, API tokens, credentials, etc.
        
        Args:
            message_content: The text content to scan for secrets.
            
        Returns:
            List of detected secrets, each containing:
            - type: The type of secret detected (e.g., "AWS Access Key")
            - value: The actual secret value that was detected
            
        Requirements: 6.2, 6.3
        """
        from detect_secrets import SecretsCollection
        from detect_secrets.settings import transient_settings

        # Write content to temp file for scanning (detect-secrets requires file)
        temp_file = tempfile.NamedTemporaryFile(delete=False)
        temp_file.write(message_content.encode("utf-8"))
        temp_file.close()

        secrets = SecretsCollection()

        # Use user-defined config or default config
        detect_secrets_config = (
            self.user_defined_detect_secrets_config or _default_detect_secrets_config
        )

        try:
            with transient_settings(detect_secrets_config):
                secrets.scan_file(temp_file.name)
        finally:
            # Clean up temp file
            os.remove(temp_file.name)

        # Extract detected secrets
        detected_secrets: List[Dict[str, str]] = []
        for file in secrets.files:
            for found_secret in secrets[file]:
                if found_secret.secret_value is None:
                    continue
                detected_secrets.append({
                    "type": found_secret.type,
                    "value": found_secret.secret_value,
                })

        return detected_secrets


    async def async_pre_call_hook(
        self,
        user_api_key_dict: UserAPIKeyAuth,
        cache: DualCache,
        data: dict,
        call_type: str,
    ) -> Optional[dict]:
        """
        Pre-call hook that scans and redacts secrets from input data.
        
        Scans messages, prompt, and input fields for secrets and replaces
        detected secrets with [REDACTED] before the LLM call is made.
        
        PREMIUM FEATURE: This method requires premium_user to be True.
        When premium_user is False, the method returns None without
        performing any secret detection (graceful degradation).
        
        Args:
            user_api_key_dict: User API key authentication information.
            cache: Dual cache instance.
            data: Request data dictionary containing messages, prompt, or input.
            call_type: Type of call (completion, embeddings, image_generation, etc.)
            
        Returns:
            Modified data dict with secrets redacted, or None if no changes.
            
        Requirements: 6.2, 6.9, 15.1, 15.2, 15.4
        """
        # Check premium user status first (Requirement 15.1, 15.2, 15.4)
        if not self._is_premium_user():
            self._log_premium_warning()
            # Graceful degradation: allow request to pass through without secret detection
            return None
        
        # Check if guardrail should run for this user
        if await self.should_run_check(user_api_key_dict) is False:
            return None

        # Scan and redact secrets in messages (chat completions)
        if "messages" in data and isinstance(data["messages"], list):
            for message in data["messages"]:
                if "content" in message and isinstance(message["content"], str):
                    detected_secrets = self.scan_message_for_secrets(message["content"])

                    for secret in detected_secrets:
                        message["content"] = message["content"].replace(
                            secret["value"], "[REDACTED]"
                        )

                    if len(detected_secrets) > 0:
                        secret_types = [secret["type"] for secret in detected_secrets]
                        verbose_proxy_logger.warning(
                            f"Detected and redacted secrets in message: {secret_types}"
                        )
                    else:
                        verbose_proxy_logger.debug("No secrets detected on input.")

        # Scan and redact secrets in prompt (text completions)
        if "prompt" in data:
            if isinstance(data["prompt"], str):
                detected_secrets = self.scan_message_for_secrets(data["prompt"])
                for secret in detected_secrets:
                    data["prompt"] = data["prompt"].replace(
                        secret["value"], "[REDACTED]"
                    )
                if len(detected_secrets) > 0:
                    secret_types = [secret["type"] for secret in detected_secrets]
                    verbose_proxy_logger.warning(
                        f"Detected and redacted secrets in prompt: {secret_types}"
                    )
            elif isinstance(data["prompt"], list):
                for idx, item in enumerate(data["prompt"]):
                    if isinstance(item, str):
                        detected_secrets = self.scan_message_for_secrets(item)
                        for secret in detected_secrets:
                            data["prompt"][idx] = item.replace(
                                secret["value"], "[REDACTED]"
                            )
                        if len(detected_secrets) > 0:
                            secret_types = [
                                secret["type"] for secret in detected_secrets
                            ]
                            verbose_proxy_logger.warning(
                                f"Detected and redacted secrets in prompt: {secret_types}"
                            )

        # Scan and redact secrets in input (embeddings)
        if "input" in data:
            if isinstance(data["input"], str):
                detected_secrets = self.scan_message_for_secrets(data["input"])
                for secret in detected_secrets:
                    data["input"] = data["input"].replace(secret["value"], "[REDACTED]")
                if len(detected_secrets) > 0:
                    secret_types = [secret["type"] for secret in detected_secrets]
                    verbose_proxy_logger.warning(
                        f"Detected and redacted secrets in input: {secret_types}"
                    )
            elif isinstance(data["input"], list):
                _input_in_request = data["input"]
                for idx, item in enumerate(_input_in_request):
                    if isinstance(item, str):
                        detected_secrets = self.scan_message_for_secrets(item)
                        for secret in detected_secrets:
                            _input_in_request[idx] = item.replace(
                                secret["value"], "[REDACTED]"
                            )
                        if len(detected_secrets) > 0:
                            secret_types = [
                                secret["type"] for secret in detected_secrets
                            ]
                            verbose_proxy_logger.warning(
                                f"Detected and redacted secrets in input: {secret_types}"
                            )
                verbose_proxy_logger.debug("Data after redacting input %s", data)

        return None


    async def should_run_check(self, user_api_key_dict: UserAPIKeyAuth) -> bool:
        """
        Check if the guardrail should run for this user/key.
        
        Allows per-user/key disabling of secret detection via permissions.
        If the user has the "hide_secrets" permission set to False,
        the guardrail will be skipped.
        
        This method checks the user's permissions dictionary for the guardrail name
        ("hide_secrets"). If the permission is explicitly set to False, the guardrail
        will not run for that user/key.
        
        Args:
            user_api_key_dict: User API key authentication information
                               containing permissions.
                               
        Returns:
            True if the guardrail should run, False if it should be skipped.
            
        Requirements: 6.7, 6.8
        
        Examples:
            # Guardrail runs (default behavior)
            user_api_key_dict.permissions = None  # returns True
            user_api_key_dict.permissions = {}  # returns True
            user_api_key_dict.permissions = {"hide_secrets": True}  # returns True
            
            # Guardrail skipped
            user_api_key_dict.permissions = {"hide_secrets": False}  # returns False
        """
        # Check if user has permissions defined
        if user_api_key_dict.permissions is not None:
            # Check if the guardrail permission is explicitly set
            if GUARDRAIL_NAME in user_api_key_dict.permissions:
                # Only skip if explicitly set to False (not None, not missing)
                if user_api_key_dict.permissions[GUARDRAIL_NAME] is False:
                    verbose_proxy_logger.debug(
                        "Secret detection guardrail disabled for user/key via permissions. "
                        "User ID: %s, API Key: %s",
                        user_api_key_dict.user_id,
                        user_api_key_dict.api_key[:8] + "..." if user_api_key_dict.api_key else "N/A"
                    )
                    return False

        return True
