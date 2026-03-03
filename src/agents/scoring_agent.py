from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any

from src.agents.base import BaseAgent, AgentError
from src.agents.context import AgentContext
from src.scoring.scorer import SignalScorer, ScoredPost
from src.scoring.config import ScoringConfig
from src.core.llm_client import LLMClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_scoring_prompt() -> str:
    from src.prompts import SCORING
    return SCORING


class ScoringAgent(BaseAgent):
    name  = "ScoringAgent"
    stage = 2

    def __init__(self) -> None:
        self._llm = LLMClient.from_config_for_stage("scoring")

    def _execute(self, context: AgentContext) -> dict[str, Any]:
        if not context.posts:
            raise AgentError(self.name, "[ScoringAgent] No posts — IngestAgent must run first.")

        cfg        = ScoringConfig(threshold=context.config.threshold)
        scorer     = SignalScorer(cfg)
        ranked     = scorer.filter_and_rank(context.posts, threshold=context.config.threshold)
        all_scored = scorer.score_posts(context.posts)
        stats      = scorer.get_stats(all_scored)
        top     = context.config.top
        display = ranked if top is None else ranked[:top]

        if not display:
            raise AgentError(
                self.name,
                f"[ScoringAgent] No posts passed the scoring threshold ({context.config.threshold})."
                "Lower the threshold or add more source data.",
                recoverable=False,
            )

        prompt_tpl   = _load_scoring_prompt()
        llm_assessed = 0
        llm_errors   = 0

        for sp in display:
            try:
                self._llm_qualify(sp, prompt_tpl, cfg)
                llm_assessed += 1
            except Exception as exc:
                llm_errors += 1
                self._apply_fallback_scores(sp, cfg)
                print(
                    f"  [ScoringAgent][WARN] LLM qualify failed for "
                    f"{sp.post.get('id', '?')}: {exc}"
                )

        display.sort(key=lambda s: s.composite_score, reverse=True)

        context.scored_posts  = all_scored
        context.display_posts = display
        context.score_stats   = {
            **stats,
            "llm_assessed": llm_assessed,
            "llm_errors":   llm_errors,
            "llm_provider": self._llm.provider,
        }

        return {
            "_message":      f"{stats['passed_threshold']} posts scored | "
                             f"{llm_assessed} LLM-qualified | top {len(display)} selected",
            "total_scored":  stats.get("total_posts", 0),
            "passed":        stats.get("passed_threshold", 0),
            "display_count": len(display),
            "llm_assessed":  llm_assessed,
            "llm_provider":  self._llm.provider,
        }

    
    def _llm_qualify(
        self,
        sp: ScoredPost,
        prompt_tpl: str,
        cfg: ScoringConfig,
    ) -> None:
        body = textwrap.shorten(
            sp.post.get("bodyText", ""),
            width=cfg.llm_scoring.max_body_chars,
            placeholder="…",
        )
        matched_kw = ", ".join(
            sp.factor_breakdowns.get("relevance", {}).get("matched_keywords", [])[:5]
        ) or "none"

        user_prompt = prompt_tpl.format(
            composite_score=f"{sp.composite_score:.1f}",
            matched_keywords=matched_kw,
            body_text=body,
        )
        system_prompt = (
            "You are a senior AI content curator. "
            "Evaluate the post and return ONLY valid JSON — no explanation."
        )

        data = self._llm.complete_json(system_prompt, user_prompt)

        novelty_score     = float(data.get("novelty_score",     cfg.llm_scoring.fallback_score))
        reusability_score = float(data.get("reusability_score", cfg.llm_scoring.fallback_score))
        recommendation    = str(data.get("recommendation", "include"))

        novelty_score     = max(0.0, min(100.0, novelty_score))
        reusability_score = max(0.0, min(100.0, reusability_score))

        sp.factor_scores["novelty"]     = novelty_score
        sp.factor_scores["reusability"] = reusability_score

        sp.factor_breakdowns["novelty"] = {
            "source":   "llm",
            "score":    novelty_score,
            "reason":   data.get("novelty_reason", ""),
            "keywords": data.get("novelty_keywords", []),
        }
        sp.factor_breakdowns["reusability"] = {
            "source":   "llm",
            "score":    reusability_score,
            "reason":   data.get("reusability_reason", ""),
            "keywords": data.get("reusability_keywords", []),
        }

        sp.weighted_contributions["novelty"]     = novelty_score     * cfg.weights.get("novelty",     0.0)
        sp.weighted_contributions["reusability"] = reusability_score * cfg.weights.get("reusability", 0.0)

        sp.composite_score = max(0.0, min(100.0, sum(sp.weighted_contributions.values())))
        sp.passes_threshold = sp.composite_score >= cfg.threshold
        sp.score_label      = SignalScorer._label(sp.composite_score)
        sp.post["_llm_recommendation"] = recommendation

    def _apply_fallback_scores(self, sp: ScoredPost, cfg: ScoringConfig) -> None:

        fallback = cfg.llm_scoring.fallback_score
        sp.factor_scores["novelty"]     = fallback
        sp.factor_scores["reusability"] = fallback

        sp.factor_breakdowns["novelty"]     = {"source": "fallback", "score": fallback}
        sp.factor_breakdowns["reusability"] = {"source": "fallback", "score": fallback}

        sp.weighted_contributions["novelty"]     = fallback * cfg.weights.get("novelty",     0.0)
        sp.weighted_contributions["reusability"] = fallback * cfg.weights.get("reusability", 0.0)

        sp.composite_score  = max(0.0, min(100.0, sum(sp.weighted_contributions.values())))
        sp.passes_threshold = sp.composite_score >= cfg.threshold
        sp.score_label      = SignalScorer._label(sp.composite_score)
        sp.post["_llm_recommendation"] = "include"
