"""
This plugin searches for GCP API Keys.
"""

import re
from typing import List

from detect_secrets.plugins.base import RegexBasedDetector


class GCPApiKeyDetector(RegexBasedDetector):
    """Scans for GCP API Keys."""

    @property
    def secret_type(self) -> str:
        return "GCP API Key"

    @property
    def denylist(self) -> List[re.Pattern]:
        return [
            re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
        ]
