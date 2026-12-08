"""Where the releases are read, and the states an install is in against them."""

from __future__ import annotations

import re
from enum import StrEnum

from shared.definitions.about import DOCUMENTATION_URL, REPOSITORY, REPOSITORY_URL

RELEASES_API = f"https://api.github.com/repos/{REPOSITORY}/releases"
RELEASES_URL = f"{REPOSITORY_URL}/releases"
UPDATE_GUIDE_URL = f"{DOCUMENTATION_URL}/pentesters/update/"

DAILY_JOB = "updates"

RELEASES_PER_CHECK = 30
MAX_LISTED_RELEASES = 10
MAX_NOTES_CHARS = 20_000
MAX_RESPONSE_BYTES = 4 << 20
CHECK_TIMEOUT_SECONDS = 10.0
MIN_CHECK_INTERVAL_SECONDS = 60
MAX_VERSION_LENGTH = 64
MAX_ERROR_LENGTH = 300

SECURITY_HEADING = re.compile(r"^#{1,6}\s*security\b", re.IGNORECASE | re.MULTILINE)

RELEASE_COMMAND = "sudo rengine update {tag}"
RELEASE_NOTE = (
    "Run on the host. The command saves a database snapshot, stops the services "
    "and starts {version}. Stages in flight run again after the update."
)
SOURCE_COMMANDS: tuple[str, ...] = ("git pull", "sudo bash install.sh --build")
SOURCE_NOTE = (
    "Run in the source checkout on the host and choose Keep the settings and "
    "redeploy. The installer builds the images, saves a database snapshot, stops "
    "the services and starts the new build. Stages in flight run again after the "
    "update."
)

NO_ANSWER = "GitHub did not answer. Check that the host reaches api.github.com."
LIMIT_SPENT = "GitHub refused the request. The hourly limit of this address is spent."
REFUSED = "GitHub answered {status}."
UNREADABLE = "GitHub's answer was not read."


class UpdateStatus(StrEnum):
    AVAILABLE = "available"
    CURRENT = "current"
    UNCHECKED = "unchecked"
    OFF = "off"
    UNSUPPORTED = "unsupported"


class InstallKind(StrEnum):
    RELEASE = "release"
    SOURCE = "source"
    DEVELOPMENT = "development"
