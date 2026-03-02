"""
processing/synthesizer.py
--------------------------
Content Synthesizer — LLM-driven, prompt-file-based.

Pipeline
--------
  ScoredPost + ScrubResult
      ↓  load prompt template from file
      ↓  fill template with post context
      ↓  LLMClient.complete_json()
      ↓  SynthesizedPost (headline, insight, takeaway, meta)

Prompt files live in: src/processing/prompts/
LLM config lives in:  src/config/llm_config.py
API keys come from:   .env  (or environment variables)

SYNTHESIS vs SUMMARY
---------------------
Bad (summary):  "John posted about using Claude for code review."
Good (synthesis): "A practical pattern is emerging for AI-assisted code review:
                   pre-commit hooks routing code to Claude for security and style
                   checks, with human override. Teams report fewer review cycles."
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.scoring.scorer import ScoredPost
from src.processing.scrubber import ScrubResult
from src.core.llm_client import LLMClient, load_llm_config

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ─────────────────────────────────────────────────────────────────────────────
# Category detection signals
# ─────────────────────────────────────────────────────────────────────────────

_CATEGORY_SIGNALS: dict[str, list[str]] = {
    "success_story": [
        "shipped", "launched", "deployed", "went live", "in production",
        "measurable", "impact", "improved", "reduced", "saved",
        "delivered", "completed", "milestone", "roi",
    ],
    "tool_review": [
        "tried", "tested", "evaluated", "compared", " vs ", "versus",
        "benchmark", "library", "framework", "sdk",
        "pros and cons", "hands on", "deep dive", "first look",
    ],
    "experiment": [
        "experiment", "experimenting", "prototype", "prototyping",
        "proof of concept", "poc", "spike", "early results",
        "in progress", "wip", "testing approach", "trying out",
    ],
    "event": [
        "hackathon", "build hour", "workshop", "webinar", "summit",
        "conference", "demo day", "sprint", "innovation day", "register",
        "join us", "fireside", "challenge",
    ],
}

CATEGORY_LABELS: dict[str, str] = {
    "success_story": "🏆 Success Story",
    "tool_review":   "🛠️  Tool Review",
    "experiment":    "🧪 Experiment & Build",
    "event":         "📅 Upcoming Event",
    "general":       "💡 AI Insight",
}


# ─────────────────────────────────────────────────────────────────────────────
# Output model
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class SynthesizedPost:
    post_id:               str
    headline:              str
    insight:               str
    takeaway:              str
    category_label:        str
    category_key:          str
    source_author:         str
    composite_score:       float
    synthesis_mode:        str           # "llm" | "stub"
    llm_provider:          str           # "openai" | "stub"
    llm_model:             str
    llm_latency_ms:        int
    human_review_required: bool          = False
    review_flags:          list[str]     = field(default_factory=list)
    risk_level:            str           = "low"

    def to_dict(self) -> dict[str, Any]:
        return {
            "post_id":               self.post_id,
            "headline":              self.headline,
            "insight":               self.insight,
            "takeaway":              self.takeaway,
            "category_label":        self.category_label,
            "category_key":          self.category_key,
            "source_author":         self.source_author,
            "composite_score":       round(self.composite_score, 2),
            "synthesis_mode":        self.synthesis_mode,
            "llm_provider":          self.llm_provider,
            "llm_model":             self.llm_model,
            "llm_latency_ms":        self.llm_latency_ms,
            "human_review_required": self.human_review_required,
            "review_flags":          self.review_flags,
            "risk_level":            self.risk_level,
        }



class PromptLoader:
    """Loads prompt templates from the src.processing.prompts package."""

    def __init__(self) -> None:
        from src.processing.prompts import get_prompt
        self._get_prompt = get_prompt

    def load(self, key: str) -> str:
        prompt = self._get_prompt(key)
        if not prompt:
            raise KeyError(f"Prompt '{key}' not found in src.processing.prompts")
        return prompt

    def fill(self, key: str, **kwargs: Any) -> str:
        template = self.load(key)
        return template.format(**kwargs)


class Synthesizer:
    """
    LLM-driven synthesizer. Loads all configuration and prompts from files.

    Configuration
    -------------
    - LLM provider/model: src/config/llm_config.py
    - Prompt templates:   src.processing.prompts module
    - API keys:           .env  (or environment variables)

    Usage
    -----
        syn = Synthesizer()
        result = syn.synthesize(scored_post, scrub_result)
    """

    def __init__(self, llm_client: "LLMClient | None" = None) -> None:
        self._cfg     = load_llm_config()
        self._client  = llm_client or LLMClient.from_config()
        self._syn_cfg = self._cfg.get("synthesis", {})
        self._max_chars = int(self._syn_cfg.get("max_input_chars", 2000))

        self._prompts = PromptLoader()

        self._category_prompt: dict[str, str] = {
            "success_story": "success_story",
            "tool_review":   "tool_review",
            "experiment":    "experiment",
            "event":         "event",
            "general":       "general",
        }
        self._system_prompt_key = "system"

    def synthesize(
        self,
        scored: ScoredPost,
        scrub:  ScrubResult,
    ) -> SynthesizedPost:
        post     = scored.post
        category = self._detect_category(scored, scrub.cleaned_text or post.get("bodyText", ""))
        text     = textwrap.shorten(
            scrub.cleaned_text or post.get("bodyText", ""),
            width=self._max_chars,
            placeholder="…",
        )

        system_prompt = self._prompts.load(self._system_prompt_key)
        user_prompt   = self._build_user_prompt(category, text, scored)

        llm_resp = self._client.complete(system_prompt, user_prompt)
        data     = llm_resp.as_json()

        return SynthesizedPost(
            post_id=               post.get("id", ""),
            headline=              data.get("headline", ""),
            insight=               data.get("insight",  ""),
            takeaway=              data.get("takeaway", ""),
            category_label=        CATEGORY_LABELS.get(category, "💡 AI Insight"),
            category_key=          category,
            source_author=         self._format_author(post),
            composite_score=       scored.composite_score,
            synthesis_mode=        "stub" if llm_resp.provider == "stub" else "llm",
            llm_provider=          llm_resp.provider,
            llm_model=             llm_resp.model,
            llm_latency_ms=        llm_resp.latency_ms,
            human_review_required= (
                bool(scrub.human_review_flags)
                or (self._syn_cfg.get("flag_high_risk", True) and scrub.risk_level == "high")
            ),
            review_flags=          scrub.human_review_flags,
            risk_level=            scrub.risk_level,
        )

    def synthesize_batch(
        self,
        scored_posts:  list[ScoredPost],
        scrub_results: list[ScrubResult],
    ) -> list[SynthesizedPost]:
        results = []
        for sp, sr in zip(scored_posts, scrub_results):
            try:
                results.append(self.synthesize(sp, sr))
            except Exception as e:
                print(f"  [Synthesizer][WARN] Failed for post {sp.post.get('id','?')}: {e}")
                results.append(self._error_placeholder(sp, sr, str(e)))
        return results

    def _build_user_prompt(self, category: str, text: str, scored: ScoredPost) -> str:
        tpl_key = self._category_prompt.get(category, "general")
        sp      = scored.post
        fb      = scored.factor_breakdowns

        return self._prompts.fill(
            tpl_key,
            composite_score=f"{scored.composite_score:.1f}",
            engagement_score=f"{scored.factor_scores.get('engagement', 0):.1f}",
            relevance_score=f"{scored.factor_scores.get('relevance', 0):.1f}",
            reusability_score=f"{scored.factor_scores.get('reusability', 0):.1f}",
            matched_keywords=", ".join(
                fb.get("relevance", {}).get("matched_keywords", [])[:8]
            ) or "none",
            body_text=text,
        )

    @staticmethod
    def _detect_category(scored: ScoredPost, text: str) -> str:
        # Scorer flags take priority (deterministic, keyword-list-based)
        if scored.is_success_story:
            return "success_story"
        if scored.is_tool_review:
            return "tool_review"
        if scored.is_experiment:
            return "experiment"
        if scored.is_event:
            return "event"

        # Fallback: keyword signal count across synthesized text
        text_lower = text.lower()
        hits = {cat: sum(1 for s in sigs if s in text_lower)
                for cat, sigs in _CATEGORY_SIGNALS.items()}
        best = max(hits, key=lambda k: hits[k])
        return best if hits[best] > 0 else "general"

    @staticmethod
    def _format_author(post: dict) -> str:
        name  = post.get("authorName",     "") or ""
        title = post.get("authorJobTitle", "") or ""
        return f"{name}, {title}".strip(", ")

    @staticmethod
    def _error_placeholder(
        scored: ScoredPost,
        scrub:  ScrubResult,
        error:  str,
    ) -> SynthesizedPost:
        post = scored.post
        return SynthesizedPost(
            post_id=               post.get("id", ""),
            headline=              "[Synthesis failed — needs manual write-up]",
            insight=               error[:200],
            takeaway=              "Refer to the original post for content.",
            category_label=        "⚠️  Error",
            category_key=          "error",
            source_author=         Synthesizer._format_author(post),
            composite_score=       scored.composite_score,
            synthesis_mode=        "error",
            llm_provider=          "none",
            llm_model=             "none",
            llm_latency_ms=        0,
            human_review_required= True,
            review_flags=          ["synthesis_error"],
            risk_level=            scrub.risk_level,
        )
