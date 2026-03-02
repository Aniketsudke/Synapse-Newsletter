from .scoring import SCORING
from .scrub_check import SCRUB_CHECK
from .synthesis import (
    SYSTEM,
    SUCCESS_STORY,
    TOOL_REVIEW,
    EXPERIMENT,
    EVENT,
    GENERAL,
)


PROMPTS = {
    "system":        SYSTEM,
    "scoring":       SCORING,
    "scrub_check":   SCRUB_CHECK,
    "success_story": SUCCESS_STORY,
    "tool_review":   TOOL_REVIEW,
    "experiment":    EXPERIMENT,
    "event":         EVENT,
    "general":       GENERAL,
}


def get_prompt(key: str) -> str:
    if key.endswith(".txt"):
        key = key[:-4]
    return PROMPTS.get(key, "")
