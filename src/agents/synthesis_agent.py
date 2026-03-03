from __future__ import annotations

from collections import Counter
from typing import Any

from src.agents.base import BaseAgent, AgentError
from src.agents.context import AgentContext
from src.processing.synthesizer import Synthesizer, SynthesizedPost
from src.core.llm_client import LLMClient


class SynthesisAgent(BaseAgent):
    name  = "SynthesisAgent"
    stage = 4

    def __init__(self) -> None:
        llm = LLMClient.from_config_for_stage("synthesis")
        self._synthesizer = Synthesizer(llm_client=llm)

    def _execute(self, context: AgentContext) -> dict[str, Any]:
        if not context.display_posts:
            raise AgentError(self.name, "[SynthesisAgent] No display_posts — ScoringAgent must run first.")
        if not context.scrub_results:
            raise AgentError(self.name, "[SynthesisAgent] No scrub_results — ScrubAgent must run first.")

        if len(context.display_posts) != len(context.scrub_results):
            raise AgentError(
                self.name,
                f"[SynthesisAgent] Mismatch: {len(context.display_posts)} scored posts vs "
                f"{len(context.scrub_results)} scrub results.",
            )

        synthesized: list[SynthesizedPost] = self._synthesizer.synthesize_batch(
            context.display_posts,
            context.scrub_results,
        )

        if not synthesized:
            raise AgentError(self.name, "[SynthesisAgent] Synthesis produced no results.", recoverable=False)

        modes       = [p.synthesis_mode for p in synthesized]
        latencies   = [p.llm_latency_ms for p in synthesized if p.llm_latency_ms]
        review_cnt  = sum(1 for p in synthesized if p.human_review_required)
        error_cnt   = sum(1 for p in synthesized if p.synthesis_mode == "error")

        category_counts: dict[str, int] = Counter(p.category_key for p in synthesized)

        risk_counts: dict[str, int] = Counter(p.risk_level for p in synthesized)

        dominant_mode = max(set(modes), key=modes.count)
        avg_latency   = round(sum(latencies) / len(latencies), 1) if latencies else 0
        max_latency   = max(latencies) if latencies else 0

        llm_provider = self._synthesizer._client.provider
        llm_model    = (
            self._synthesizer._client._model
            if hasattr(self._synthesizer._client, "_model")
            else "stub"
        )

        stats = {
            "synthesized_count":  len(synthesized),
            "error_count":        error_cnt,
            "review_required":    review_cnt,
            "synthesis_mode":     dominant_mode,
            "llm_provider":       llm_provider,
            "llm_model":          llm_model,
            "avg_latency_ms":     avg_latency,
            "max_latency_ms":     max_latency,
            "categories":         dict(category_counts),
            "risk_distribution":  dict(risk_counts),
        }

        context.synthesized_posts = synthesized
        context.synthesis_stats   = stats

        cat_summary = ", ".join(
            f"{cnt} {cat.replace('_', ' ')}"
            for cat, cnt in sorted(category_counts.items(), key=lambda x: -x[1])
        )

        return {
            "_message": (
                f"[SynthesisAgent] Synthesized {len(synthesized)} posts via {llm_provider} "
                f"({dominant_mode} mode) — "
                f"{review_cnt} flagged for review, {error_cnt} errors | "
                f"Categories: {cat_summary}"
            ),
            **stats,
        }
