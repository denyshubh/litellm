"""
This plugin searches for Slack tokens.
"""

import re
from typing import List

from detect_secrets.plugins.base import RegexBasedDetector


class SlackDetector(RegexBasedDetector):
    """Scans for Slack tokens."""

    @property
    def secret_type(self) -> str:
        return "Slack Token"

    @property
    def denylist(self) -> List[re.Pattern]:
        return [
            # Slack Bot Token
            re.compile(r"xoxb-[0-9]{10,13}-[0-9]{10,13}-[a-zA-Z0-9]{24}"),
            # Slack User Token
            re.compile(r"xoxp-[0-9]{10,13}-[0-9]{10,13}-[a-zA-Z0-9]{24}"),
            # Slack App Token
            re.compile(r"xapp-[0-9]-[A-Z0-9]{10,13}-[0-9]{10,13}-[a-zA-Z0-9]{64}"),
            # Slack Webhook URL
            re.compile(
                r"https://hooks\.slack\.com/services/T[a-zA-Z0-9_]{8,}/B[a-zA-Z0-9_]{8,}/[a-zA-Z0-9_]{24}"
            ),
        ]
