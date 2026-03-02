from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.scoring.config import ScoringConfig, DEFAULT_CONFIG
from src.scoring.factors import (
    score_engagement,
    score_relevance,
    score_author_expertise,
    detect_special_categories,
)


@dataclass
class ScoredPost:

    post: dict[str, Any]
    composite_score: float = 0.0
    factor_scores: dict[str, float] = field(default_factory=dict)
    factor_breakdowns: dict[str, dict] = field(default_factory=dict)
    weighted_contributions: dict[str, float] = field(default_factory=dict)
    categories: dict[str, Any] = field(default_factory=dict)

    is_event: bool         = False
    is_tool_review: bool   = False
    is_success_story: bool = False
    is_experiment: bool    = False
    passes_threshold: bool = False
    score_label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id":           self.post.get("id"),
            "authorName":   self.post.get("authorName"),
            "authorEmail":  self.post.get("authorEmail"),
            "authorJobTitle": self.post.get("authorJobTitle"),
            "createdAt":    self.post.get("createdAt"),
            "bodyText":     self.post.get("bodyText", "")[:300] + "…"
                            if len(self.post.get("bodyText", "")) > 300
                            else self.post.get("bodyText", ""),
            "links":        self.post.get("links", []),
            "composite_score":        round(self.composite_score, 2),
            "score_label":            self.score_label,
            "passes_threshold":       self.passes_threshold,
            "factor_scores":          {k: round(v, 2) for k, v in self.factor_scores.items()},
            "weighted_contributions": {k: round(v, 2) for k, v in self.weighted_contributions.items()},
            "factor_breakdowns":      self.factor_breakdowns,
            "is_event":               self.is_event,
            "is_tool_review":         self.is_tool_review,
            "is_success_story":       self.is_success_story,
            "is_experiment":          self.is_experiment,
            "categories":             self.categories,
        }


class SignalScorer:
    FACTOR_FUNCTIONS = {
        "engagement":       score_engagement,
        "relevance":        score_relevance,
        "author_expertise": score_author_expertise,
    }

    FACTOR_CONFIGS = {
        "engagement":       lambda cfg: cfg.engagement,
        "relevance":        lambda cfg: cfg.relevance,
        "author_expertise": lambda cfg: cfg.expertise,
    }

    def __init__(self, config: ScoringConfig | None = None) -> None:
        self.config = config or DEFAULT_CONFIG

    def score_post(self, post: dict[str, Any]) -> ScoredPost:
        factor_scores:          dict[str, float] = {}
        factor_breakdowns:      dict[str, dict]  = {}
        weighted_contributions: dict[str, float] = {}

        for factor_name, fn in self.FACTOR_FUNCTIONS.items():
            factor_cfg   = self.FACTOR_CONFIGS[factor_name](self.config)
            raw_score, breakdown = fn(post, factor_cfg)
            weight       = self.config.weights.get(factor_name, 0.0)

            factor_scores[factor_name]          = raw_score
            factor_breakdowns[factor_name]      = breakdown
            weighted_contributions[factor_name] = raw_score * weight

        # Reserve placeholder slots for LLM-injected factors so the dict
        # shape is always consistent even before LLM runs.
        for llm_factor in ("novelty", "reusability"):
            factor_scores[llm_factor]          = 0.0
            factor_breakdowns[llm_factor]      = {"source": "pending_llm"}
            weighted_contributions[llm_factor] = 0.0

        heuristic_composite = sum(weighted_contributions.values())

        categories = detect_special_categories(post, self.config.categories)
        passes     = heuristic_composite >= self.config.threshold

        return ScoredPost(
            post=post,
            composite_score=heuristic_composite,
            factor_scores=factor_scores,
            factor_breakdowns=factor_breakdowns,
            weighted_contributions=weighted_contributions,
            categories=categories,
            is_event=categories.get("is_event", False),
            is_tool_review=categories.get("is_tool_review", False),
            is_success_story=categories.get("is_success_story", False),
            is_experiment=categories.get("is_experiment", False),
            passes_threshold=passes,
            score_label=self._label(heuristic_composite),
        )

    def score_posts(self, posts: list[dict[str, Any]]) -> list[ScoredPost]:
        return [self.score_post(p) for p in posts]

    def filter_and_rank(
        self,
        posts: list[dict[str, Any]],
        threshold: float | None = None,
    ) -> list[ScoredPost]:
        effective_threshold = threshold if threshold is not None else self.config.threshold
        scored = self.score_posts(posts)

        kept = [
            sp for sp in scored
            if sp.composite_score >= effective_threshold
            or sp.is_event
            or sp.is_tool_review
            or sp.is_success_story
            or sp.is_experiment
        ]

        kept.sort(
            key=lambda sp: (
                -(sp.is_event or sp.is_tool_review or sp.is_success_story or sp.is_experiment),
                -sp.composite_score,
            )
        )

        return kept

    def get_stats(self, scored_posts: list[ScoredPost]) -> dict[str, Any]:
        if not scored_posts:
            return {}

        scores          = [sp.composite_score for sp in scored_posts]
        passed          = [sp for sp in scored_posts if sp.passes_threshold]
        events          = [sp for sp in scored_posts if sp.is_event]
        tool_reviews    = [sp for sp in scored_posts if sp.is_tool_review]
        success_stories = [sp for sp in scored_posts if sp.is_success_story]
        experiments     = [sp for sp in scored_posts if sp.is_experiment]

        return {
            "total_posts":               len(scored_posts),
            "passed_threshold":          len(passed),
            "filtered_out":              len(scored_posts) - len(passed),
            "events_detected":           len(events),
            "tool_reviews_detected":     len(tool_reviews),
            "success_stories_detected":  len(success_stories),
            "experiments_detected":      len(experiments),
            "score_min":   round(min(scores), 2),
            "score_max":   round(max(scores), 2),
            "score_mean":  round(sum(scores) / len(scores), 2),
            "threshold":   self.config.threshold,
            "factor_weights": self.config.weights,
        }

    @staticmethod
    def _label(score: float) -> str:
        if score >= 80:
            return "High Impact"
        if score >= 60:
            return "⭐ Notable"
        if score >= 40:
            return "📌 Relevant"
        return "🔕 Below Threshold"
