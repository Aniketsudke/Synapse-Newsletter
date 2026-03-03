"""
scoring/config.py
-----------------
Configurable weights, thresholds, and scoring parameters for the
Apexon Newsletter Signal Scoring Engine.

All weights MUST sum to 1.0.  Adjust per editorial need.

NOVELTY and REUSABILITY are now scored exclusively by the LLM
(see ScoringAgent._llm_qualify).  Their weights in FACTOR_WEIGHTS still
control how much each contributes to the composite score, but no keyword
heuristics are used — the LLM is the sole judge.
"""

from dataclasses import dataclass, field


FACTOR_WEIGHTS: dict[str, float] = {
    "engagement":       0.30,
    "relevance":        0.30,  
    "reusability":      0.20,  
    "novelty":          0.10,  
    "author_expertise": 0.10,
}

assert abs(sum(FACTOR_WEIGHTS.values()) - 1.0) < 1e-9, (
    "FACTOR_WEIGHTS must sum to 1.0"
)


SCORE_MIN: float = 0.0
SCORE_MAX: float = 100.0
DEFAULT_THRESHOLD: float = 40.0


@dataclass
class EngagementConfig:
    reaction_cap: int    = 20
    reaction_weight: float = 0.50
    reply_weight: float    = 0.30
    depth_weight: float    = 0.20
    reply_cap: int = 10
    depth_cap: int = 5


@dataclass
class RelevanceConfig:
    per_keyword_score: float = 8.0
    max_score: float         = 100.0


@dataclass
class ExpertiseConfig:
    senior_score: float       = 80.0
    junior_score: float       = 60.0
    default_score: float      = 40.0


@dataclass
class CategoryConfig:
    event_keyword_threshold: int         = 1
    tool_review_keyword_threshold: int   = 2
    success_story_keyword_threshold: int = 2
    experiment_keyword_threshold: int    = 2



@dataclass
class LLMScoringConfig:
  
    algo_weight: float    = 0.60
    llm_weight: float     = 0.40
    max_body_chars: int   = 1200
    fallback_score: float = 50.0




@dataclass
class ScoringConfig:
    weights: dict[str, float]    = field(default_factory=lambda: FACTOR_WEIGHTS)
    threshold: float             = DEFAULT_THRESHOLD
    engagement: EngagementConfig = field(default_factory=EngagementConfig)
    relevance: RelevanceConfig   = field(default_factory=RelevanceConfig)
    expertise: ExpertiseConfig   = field(default_factory=ExpertiseConfig)
    categories: CategoryConfig   = field(default_factory=CategoryConfig)
    llm_scoring: LLMScoringConfig = field(default_factory=LLMScoringConfig)


DEFAULT_CONFIG = ScoringConfig()
