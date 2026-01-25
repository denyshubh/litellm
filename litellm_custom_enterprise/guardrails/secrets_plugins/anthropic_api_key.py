"""
This plugin searches for Anthropic API Keys.
"""

import re
from typing import List

from detect_secrets.plugins.base import RegexBasedDetector


class AnthropicApiKeyDetector(RegexBasedDetector):
    """Scans for Anthropic API Keys."""

    @property
    def secret_type(self) -> str:
        return "Anthropic API Key"

    @property
    def denylist(self) -> List[re.Pattern]:
        return [
            re.compile(r"sk-ant-[a-zA-Z0-9\-_]{90,}"),
        ]
