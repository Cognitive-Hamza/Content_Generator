"""Brand profiles. Each module exposes the same prompt names:

RESEARCH_SYSTEM, WRITER_SYSTEM, WRITER_HUMAN, SOCIAL_SYSTEM, SOCIAL_HUMAN,
EDITOR_SYSTEM, EDITOR_HUMAN, SOCIAL_PLATFORM_RULES, SOCIAL_POST_TYPES,
CONTENT_TYPES. A profile with fixed promotable sites also has PLATFORMS.
"""

from . import alnafi, general

PROFILES = {
    "1": general,
    "2": alnafi,
}
BY_KEY = {p.KEY: p for p in PROFILES.values()}
