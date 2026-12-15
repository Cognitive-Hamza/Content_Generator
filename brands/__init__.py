"""Brand profiles. Each module exposes the same prompt names:

KEY, NAME, RESEARCH_SYSTEM, WRITER_SYSTEM, WRITER_HUMAN, SOCIAL_SYSTEM,
SOCIAL_HUMAN, EDITOR_SYSTEM, EDITOR_HUMAN, SOCIAL_PLATFORM_RULES,
SOCIAL_POST_TYPES, CONTENT_TYPES.

To add your own profile, copy general.py, change KEY and NAME, edit the
prompts, and register the module in PROFILES below.
"""

from . import general

PROFILES = {
    "1": general,
}
BY_KEY = {p.KEY: p for p in PROFILES.values()}
