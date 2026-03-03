from __future__ import annotations

from typing import Any
from src.agents.base import BaseAgent, AgentError
from src.agents.context import AgentContext
from src.newsletter.state import NewsletterStateManager


class ReviewAgent(BaseAgent):
    name  = "ReviewAgent"
    stage = 6

    def __init__(self) -> None:
        self._state_manager = NewsletterStateManager()

    def _execute(self, context: AgentContext) -> dict[str, Any]:
        if context.draft is None:
            return {
                "_message":"[ReviewAgent] Review skipped — no draft produced (assembly=False).",
                "skipped":     True,
            }

        if context.draft.status not in ("pending", "review"):
            return {
                "_message":   f"Draft already in '{context.draft.status}' status — skipping.",
                "status":     context.draft.status,
            }

        self._state_manager.update_status(context.draft, "review")
        context.review_status = "review"

        review_flags = sum(
            1 for p in context.synthesized_posts
            if p.human_review_required
        ) if context.synthesized_posts else 0

        return {
            "_message":        (
                f"[ReviewAgent] Issue #{context.issue_number} queued for editorial review. "
                f"{review_flags} post(s) flagged for close inspection."
            ),
            "issue_number":    context.issue_number,
            "review_status":   "review",
            "flagged_posts":   review_flags,
            "approve_endpoint": f"/api/newsletters/{context.issue_number}/approve",
            "reject_endpoint":  f"/api/newsletters/{context.issue_number}/reject",
        }
