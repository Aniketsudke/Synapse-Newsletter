from __future__ import annotations
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.constants.keywords import (
    AI_STRATEGY_KEYWORDS,
    EXPERTISE_SENIOR_KEYWORDS,
    EXPERTISE_PRACTITIONER_KEYWORDS,
    EVENT_KEYWORDS,
    TOOL_REVIEW_KEYWORDS,
    SUCCESS_STORY_KEYWORDS,
    EXPERIMENT_KEYWORDS,
)
from src.scoring.config import (
    EngagementConfig,
    RelevanceConfig,
    ExpertiseConfig,
    CategoryConfig,
)


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def _keyword_hits(text: str, keywords: list[str]) -> list[str]:
    text_lower = text.lower()
    return [kw for kw in keywords if kw in text_lower]


def _post_text(post: dict[str, Any]) -> str:
    parts = [post.get("bodyText", "")]
    for reply in post.get("replies", []):
        parts.append(reply.get("bodyText", ""))
    return " ".join(p for p in parts if p)


def score_engagement(post: dict[str, Any], cfg: EngagementConfig) -> tuple[float, dict]:
    reactions: dict[str, int] = post.get("reactions", {})
    total_reactions = reactions.get("total", sum(reactions.values()))
    reply_count     = post.get("replyCount", 0)
    depth           = post.get("depth", 0)

    reaction_score = _clamp(total_reactions / cfg.reaction_cap * 100)
    reply_score    = _clamp(reply_count    / cfg.reply_cap   * 100)
    depth_score    = _clamp(depth          / cfg.depth_cap   * 100)

    composite = (
        reaction_score * cfg.reaction_weight +
        reply_score    * cfg.reply_weight    +
        depth_score    * cfg.depth_weight
    )

    breakdown = {
        "total_reactions": total_reactions,
        "reply_count":     reply_count,
        "depth":           depth,
        "reaction_score":  round(reaction_score, 2),
        "reply_score":     round(reply_score, 2),
        "depth_score":     round(depth_score, 2),
    }
    return _clamp(composite), breakdown


def score_relevance(post: dict[str, Any], cfg: RelevanceConfig) -> tuple[float, dict]:
    full_text = _post_text(post)
    matched   = _keyword_hits(full_text, AI_STRATEGY_KEYWORDS)
    unique    = list(dict.fromkeys(matched))

    raw_score = len(unique) * cfg.per_keyword_score
    score     = _clamp(raw_score, 0, cfg.max_score)

    lead_text = full_text[:200].lower()
    lead_hits = [kw for kw in AI_STRATEGY_KEYWORDS if kw in lead_text]
    if lead_hits:
        score = _clamp(score + 10)

    breakdown = {
        "matched_keywords":  unique[:10],
        "total_unique_hits": len(unique),
        "lead_boost":        bool(lead_hits),
    }
    return score, breakdown


def score_author_expertise(post: dict[str, Any], cfg: ExpertiseConfig) -> tuple[float, dict]:
    job_title: str = (post.get("authorJobTitle") or "").lower()

    senior_hit       = _keyword_hits(job_title, EXPERTISE_SENIOR_KEYWORDS)
    practitioner_hit = _keyword_hits(job_title, EXPERTISE_PRACTITIONER_KEYWORDS)

    if senior_hit:
        score  = cfg.senior_score
        tier   = "senior"
        signal = senior_hit
    elif practitioner_hit:
        score  = cfg.practitioner_score
        tier   = "practitioner"
        signal = practitioner_hit
    else:
        score  = cfg.default_score
        tier   = "general"
        signal = []

    breakdown = {
        "job_title":       post.get("authorJobTitle", ""),
        "tier_detected":   tier,
        "matched_signals": signal,
        "note": "Seniority informs context only — substance scores decide ranking.",
    }
    return _clamp(score), breakdown


def detect_special_categories(
    post: dict[str, Any],
    cfg: CategoryConfig,
) -> dict[str, Any]:
    full_text = _post_text(post)

    event_hits        = _keyword_hits(full_text, EVENT_KEYWORDS)
    tool_review_hits  = _keyword_hits(full_text, TOOL_REVIEW_KEYWORDS)
    success_hits      = _keyword_hits(full_text, SUCCESS_STORY_KEYWORDS)
    experiment_hits   = _keyword_hits(full_text, EXPERIMENT_KEYWORDS)

    return {
        "is_event":         len(event_hits)       >= cfg.event_keyword_threshold,
        "is_tool_review":   len(tool_review_hits) >= cfg.tool_review_keyword_threshold,
        "is_success_story": len(success_hits)     >= cfg.success_story_keyword_threshold,
        "is_experiment":    len(experiment_hits)  >= cfg.experiment_keyword_threshold,
        "event_signals":         event_hits[:5],
        "tool_review_signals":   tool_review_hits[:5],
        "success_story_signals": success_hits[:5],
        "experiment_signals":    experiment_hits[:5],
    }
