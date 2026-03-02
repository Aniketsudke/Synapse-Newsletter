from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from src.agents.base import AgentResult
    from src.newsletter.assembler import AssembledNewsletter
    from src.newsletter.formatter import FormatterResult
    from src.newsletter.state import NewsletterDraft
    from src.processing.synthesizer import SynthesizedPost
    from src.processing.scrubber import ScrubResult
    from src.scoring.scorer import ScoredPost


@dataclass
class PipelineConfig:
    threshold: float      = 40.0
    top:       int | None = None
    since:     str | None = None
    until:     str | None = None
    assemble:  bool       = True



@dataclass
class AgentContext:
    run_id:    str            = field(default_factory=lambda: str(uuid.uuid4())[:8])
    config:    PipelineConfig = field(default_factory=PipelineConfig)
    started_at: str           = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    # ── Stage 1: Ingest ───────────────────────────────────────────────────────
    posts: list[dict] = field(default_factory=list)

    # ── Stage 2: Score ────────────────────────────────────────────────────────
    scored_posts:  list["ScoredPost"]  = field(default_factory=list)
    display_posts: list["ScoredPost"]  = field(default_factory=list)  # filtered, ranked
    score_stats:   dict[str, Any]      = field(default_factory=dict)

    # ── Stage 3: Scrub ────────────────────────────────────────────────────────
    scrub_results: list["ScrubResult"] = field(default_factory=list)
    scrub_stats:   dict[str, Any]      = field(default_factory=dict)

    # ── Stage 4: Synthesize ───────────────────────────────────────────────────
    synthesized_posts: list["SynthesizedPost"] = field(default_factory=list)
    synthesis_stats:   dict[str, Any]          = field(default_factory=dict)

    # ── Stage 5: Assemble ─────────────────────────────────────────────────────
    newsletter: "AssembledNewsletter | None"   = None
    artifacts:  "FormatterResult | None"       = None
    issue_number: int | None                   = None

    # ── Stage 6: Review ───────────────────────────────────────────────────────
    review_status: str | None                     = None
    draft: "NewsletterDraft | None"               = None

    # ── Audit trail ───────────────────────────────────────────────────────────
    agent_log:  list[dict[str, Any]] = field(default_factory=list)
    error_log:  list[dict[str, Any]] = field(default_factory=list)

    # ── Methods ───────────────────────────────────────────────────────────────

    def record_result(self, result: "AgentResult") -> None:
        self.agent_log.append(result.to_dict())

    def record_error(
        self,
        stage: int,
        agent_name: str,
        reason: str,
        recoverable: bool = True,
    ) -> None:
        self.error_log.append({
            "stage":       stage,
            "agent":       agent_name,
            "reason":      reason,
            "recoverable": recoverable,
            "ts":          datetime.now(timezone.utc).isoformat(),
        })

    def has_fatal_error(self) -> bool:
        return any(not e["recoverable"] for e in self.error_log)

    def to_summary(self) -> dict[str, Any]:
        
        draft = self.draft
        return {
            "run_id":        self.run_id,
            "started_at":    self.started_at,
            "issue_number":  self.issue_number,
            "review_status": self.review_status,
            "publish_date":  draft.publish_date if draft else None,
            "review_deadline": draft.review_deadline if draft else None,
            "score_stats":   self.score_stats,
            "scrub_stats":   self.scrub_stats,
            "synthesis_stats": self.synthesis_stats,
            "artifacts":     self.artifacts.to_dict() if self.artifacts else None,
            "agent_log":     self.agent_log,
            "errors":        self.error_log,
        }
