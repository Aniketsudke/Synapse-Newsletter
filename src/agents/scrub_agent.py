from __future__ import annotations

import re
import textwrap
from pathlib import Path
from typing import Any

from src.agents.base import BaseAgent, AgentError
from src.agents.context import AgentContext
from src.processing.scrubber import ContentScrubber, ScrubResult
from src.core.llm_client import LLMClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_MAX_CHARS   = 2000   


def _load_scrub_prompt() -> str:
    from src.processing.prompts import SCRUB_CHECK
    return SCRUB_CHECK



_RISK_RANK = {"low": 0, "medium": 1, "high": 2}

def _escalate_risk(current: str, proposed: str) -> str:
    return proposed if _RISK_RANK.get(proposed, 0) > _RISK_RANK.get(current, 0) else current



class ScrubAgent(BaseAgent):
    name  = "ScrubAgent"
    stage = 3

    def __init__(self) -> None:
        self._scrubber    = ContentScrubber()
        self._llm         = LLMClient.from_config_for_stage("scrub")
        self._prompt_tpl  = _load_scrub_prompt()

    def _execute(self, context: AgentContext) -> dict[str, Any]:
        if not context.display_posts:
            raise AgentError(self.name, "No display_posts — ScoringAgent must run first.")

        results: list[ScrubResult] = []
        llm_checks      = 0
        llm_redactions  = 0
        llm_flags_added = 0

        for sp in context.display_posts:
            scrub = self._scrubber.scrub(sp.post)
            category = self._infer_category(sp)

            try:
                before_flags = len(scrub.human_review_flags)
                before_log   = len(scrub.redaction_log)

                scrub = self._llm_check(scrub, category)

                llm_checks      += 1
                llm_redactions  += len(scrub.redaction_log) - before_log
                llm_flags_added += len(scrub.human_review_flags) - before_flags

            except Exception as exc:
                print(
                    f"  [ScrubAgent][WARN] LLM scrub check failed for "
                    f"{sp.post.get('id', '?')}: {exc}"
                )

            results.append(scrub)

        modified_ct    = sum(1 for r in results if r.was_modified)
        high_risk_ct   = sum(1 for r in results if r.risk_level == "high")
        medium_risk_ct = sum(1 for r in results if r.risk_level == "medium")
        redaction_ct   = sum(len(r.redaction_log) for r in results)
        flag_ct        = sum(len(r.human_review_flags) for r in results)

        context.scrub_results = results
        context.scrub_stats   = {
            "total_scrubbed":     len(results),
            "modified":           modified_ct,
            "high_risk":          high_risk_ct,
            "medium_risk":        medium_risk_ct,
            "total_redactions":   redaction_ct,
            "review_flags":       flag_ct,
            "llm_checks":         llm_checks,
            "llm_redactions":     llm_redactions,
            "llm_flags_added":    llm_flags_added,
            "llm_provider":       self._llm.provider,
        }

        return {
            "_message": (
                f"{modified_ct}/{len(results)} posts modified · "
                f"{redaction_ct} redactions · "
                f"{flag_ct} review flags · "
                f"{llm_checks} LLM checks ({llm_redactions} extra redactions)"
            ),
            **context.scrub_stats,
        }


    def _llm_check(self, scrub: ScrubResult, category: str) -> ScrubResult:
       
        redaction_summary = (
            ", ".join(
                f"{e['category']}({e.get('match_count', 1)})"
                for e in scrub.redaction_log
            ) or "none"
        )

        user_prompt = self._prompt_tpl.format(
            category          = category,
            risk_level        = scrub.risk_level,
            redaction_summary = redaction_summary,
            scrubbed_text     = textwrap.shorten(
                scrub.cleaned_text, width=_MAX_CHARS, placeholder="…"
            ),
        )

        system_prompt = (
            "You are an automated sensitive content compliance reviewer. "
            "Identify context-sensitive issues that regex patterns cannot catch. "
            "Return ONLY valid JSON."
        )

        data = self._llm.complete_json(system_prompt, user_prompt)

        # ── Apply LLM-identified redactions ──────────────────────────────────
        redactions = data.get("redactions", [])
        if isinstance(redactions, list):
            for entry in redactions:
                match_str   = entry.get("match", "")
                replacement = entry.get("replacement", "")
                category_lbl = entry.get("category", "llm_auto_fix")
                reason       = entry.get("reason", "")

                if match_str and replacement:
                    pattern = re.compile(re.escape(match_str), re.IGNORECASE)
                    if pattern.search(scrub.cleaned_text):
                        scrub.cleaned_text = pattern.sub(replacement, scrub.cleaned_text)
                        scrub.was_modified = True
                        scrub.redaction_log.append({
                            "category":    category_lbl,
                            "matched":     match_str[:80],
                            "replacement": replacement[:80],
                            "reason":      reason[:150],
                            "source":      "llm_layer2",
                        })

        # ── Apply LLM-provided revised_text (when no individual redactions) ──
        revised = data.get("revised_text", "").strip()
        if revised and revised != scrub.cleaned_text and not redactions:
            scrub.cleaned_text = revised
            scrub.was_modified = True

        # ── Merge review flags ───────────────────────────────────────────────
        llm_flags = data.get("review_flags", [])
        if isinstance(llm_flags, list):
            for flag in llm_flags:
                if flag and flag not in scrub.human_review_flags:
                    scrub.human_review_flags.append(str(flag))

        # ── Escalate risk if LLM says unsafe ─────────────────────────────────
        is_safe = bool(data.get("is_safe", True))
        if not is_safe:
            scrub.risk_level = _escalate_risk(scrub.risk_level, "medium")

        # ── Escalate based on what LLM actually added ─────────────────────────
        high_cats = {"credential", "security", "pii"}
        if any(e.get("source") == "llm_layer2" and e["category"] in high_cats
               for e in scrub.redaction_log):
            scrub.risk_level = _escalate_risk(scrub.risk_level, "high")

        return scrub

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _infer_category(sp: Any) -> str:
        """Map scorer category flags to a human-readable label for the LLM prompt."""
        if getattr(sp, "is_success_story", False):
            return "success_story"
        if getattr(sp, "is_tool_review", False):
            return "tool_review"
        if getattr(sp, "is_experiment", False):
            return "experiment"
        if getattr(sp, "is_event", False):
            return "event"
        return "general"
