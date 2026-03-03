from __future__ import annotations

from datetime import datetime, timezone, timedelta
from typing import Any

from src.agents.base import BaseAgent, AgentError
from src.agents.context import AgentContext
from src.newsletter.assembler import NewsletterAssembler
from src.newsletter.formatter import NewsletterFormatter
from src.newsletter.state import NewsletterStateManager


class AssemblyAgent(BaseAgent):
    name  = "AssemblyAgent"
    stage = 5

    def __init__(self) -> None:
        self._assembler     = NewsletterAssembler()
        self._formatter     = NewsletterFormatter()
        self._state_manager = NewsletterStateManager()

    def _execute(self, context: AgentContext) -> dict[str, Any]:
        if not context.config.assemble:
            return {
                "_message": "[AssemblyAgent] Assembly skipped (assemble=False in config).",
                "skipped":  True,
            }

        if not context.synthesized_posts:
            raise AgentError(
                self.name,
                "[AssemblyAgent] No synthesized_posts — SynthesisAgent must run first.",
            )

        issue_number = self._state_manager.next_issue_number()
        issue_date   = datetime.now(timezone.utc).date().isoformat()

        today        = datetime.now(timezone.utc).date()
        days_ahead   = (7 - today.weekday()) % 7 or 7   
        publish_date = (today + timedelta(days=days_ahead)).isoformat()

        newsletter = self._assembler.assemble(
            context.synthesized_posts,
            issue_number,
            issue_date,
        )
        artifacts = self._formatter.format_draft(newsletter)

        post_ids = [p.post_id for p in context.synthesized_posts]
        draft    = self._state_manager.create_draft(issue_number, post_ids)
        self._state_manager.set_artifacts(
            draft,
            html_path=str(artifacts.html_path),
            json_path=str(artifacts.json_path),
        )
        self._state_manager.set_publish_date(draft, publish_date)

        section_counts = {s.key: len(s.posts) for s in newsletter.sections}

        context.newsletter    = newsletter
        context.artifacts     = artifacts
        context.issue_number  = issue_number
        context.draft         = draft
        context.review_status = "pending"

        ql_count = section_counts.get("quick_links", 0)

        return {
            "_message":        (
                f"[AssemblyAgent] Issue #{issue_number} assembled — "
                f"{len([s for s in newsletter.sections if not s.is_empty])} active sections, "
                f"{ql_count} quick link(s)"
            ),
            "issue_number":    issue_number,
            "issue_date":      issue_date,
            "publish_date":    publish_date,
            "review_deadline": draft.review_deadline,
            "sections":        section_counts,
            "html_path":       str(artifacts.html_path),
            "json_path":       str(artifacts.json_path),
        }

