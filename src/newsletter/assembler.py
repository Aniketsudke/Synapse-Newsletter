from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.processing.synthesizer import SynthesizedPost

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ─────────────────────────────────────────────────────────────────────────────
# Data models
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class NewsletterSection:
    key:   str
    label: str
    posts: list[SynthesizedPost] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return len(self.posts) == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "key":        self.key,
            "label":      self.label,
            "post_count": len(self.posts),
            "posts":      [p.to_dict() for p in self.posts],
        }


@dataclass
class AssembledNewsletter:
    issue_number:      int
    issue_date:        str
    sections:          list[NewsletterSection]
    branding:          dict[str, Any]
    footer:            dict[str, Any]
    total_posts:       int
    unplaced_post_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_number": self.issue_number,
            "issue_date":   self.issue_date,
            "branding":     self.branding,
            "footer":       self.footer,
            "total_posts":  self.total_posts,
            "sections":     [s.to_dict() for s in self.sections],
            "unplaced":     self.unplaced_post_ids,
        }

    def get_section(self, key: str) -> NewsletterSection | None:
        return next((s for s in self.sections if s.key == key), None)

    @property
    def editors_pick(self) -> SynthesizedPost | None:
        """Return the single Editor's Pick post, or None."""
        sec = self.get_section("editors_pick")
        return sec.posts[0] if sec and sec.posts else None


# ─────────────────────────────────────────────────────────────────────────────
# Assembler
# ─────────────────────────────────────────────────────────────────────────────

class NewsletterAssembler:
    """
    Routes scored + scrubbed posts into the AI Synapse section template.

    Routing priority (highest composite_score wins):
      1. Editor's Pick   — top-scoring post (any category except error)
      2. Applied AI      — category: success_story
      3. Experiments & Builds — category: experiment, with keyword-signal fallback
      4. Tools & Frameworks  — category: tool_review
      5. Events & Community  — category: event
      6. Quick Links     — all remaining posts that meet min_score (target 5–10)
    """

    def __init__(self) -> None:
        from src.config.newsletter_config import get_newsletter_config
        cfg = get_newsletter_config()

        self._branding   = cfg.get("branding", {})
        self._sec_cfg    = cfg.get("sections", {})
        self._review_cfg = cfg.get("review", {})
        self._out_cfg    = cfg.get("output", {})

    # ── public ──────────────────────────────────────────────────────────────

    def assemble(
        self,
        synthesized:  list[SynthesizedPost],
        issue_number: int,
        issue_date:   str,
    ) -> AssembledNewsletter:
        ranked = sorted(synthesized, key=lambda p: p.composite_score, reverse=True)
        placed: set[str] = set()

        sections: list[NewsletterSection] = [
            # 1. Editor's Pick — single highest-scoring post (synthesis highlight)
            self._route_top_score(ranked, placed, "editors_pick"),
            # 2–5. Category-routed sections
            self._route_by_category(ranked, placed, "applied_ai"),
            self._route_by_category_with_fallback(ranked, placed, "experiments_builds"),
            self._route_by_category(ranked, placed, "tools_frameworks"),
            self._route_by_category(ranked, placed, "events_community"),
            # 6. Quick Links — 5–10 notable remainder posts
            self._route_remainder(ranked, placed, "quick_links"),
        ]

        unplaced = [p.post_id for p in ranked if p.post_id not in placed]

        return AssembledNewsletter(
            issue_number=issue_number,
            issue_date=issue_date,
            sections=sections,
            branding=self._branding,
            footer={
                "contribution_link": self._review_cfg.get("footer_contribution_link", ""),
                "feedback_link":     self._review_cfg.get("footer_feedback_link", ""),
            },
            total_posts=len(synthesized),
            unplaced_post_ids=unplaced,
        )

    # ── routing helpers ──────────────────────────────────────────────────────

    def _route_top_score(
        self,
        ranked:      list[SynthesizedPost],
        placed:      set[str],
        section_key: str,
    ) -> NewsletterSection:
        """Pick the single highest-scoring post for the Editor's Pick spotlight."""
        cfg   = self._sec_cfg.get(section_key, {})
        limit = int(cfg.get("max_posts", 1))
        posts = []
        for p in ranked:
            if p.post_id not in placed and p.category_key != "error":
                posts.append(p)
                placed.add(p.post_id)
                if len(posts) >= limit:
                    break
        return NewsletterSection(key=section_key, label=cfg.get("label", section_key), posts=posts)

    def _route_by_category(
        self,
        ranked:      list[SynthesizedPost],
        placed:      set[str],
        section_key: str,
    ) -> NewsletterSection:
        """Fill a section from posts matching a set of category keys."""
        cfg        = self._sec_cfg.get(section_key, {})
        limit      = int(cfg.get("max_posts", 3))
        categories = cfg.get("categories", [])
        posts      = []
        for p in ranked:
            if p.post_id in placed:
                continue
            if p.category_key in categories:
                posts.append(p)
                placed.add(p.post_id)
                if len(posts) >= limit:
                    break
        return NewsletterSection(key=section_key, label=cfg.get("label", section_key), posts=posts)

    def _route_by_category_with_fallback(
        self,
        ranked:      list[SynthesizedPost],
        placed:      set[str],
        section_key: str,
    ) -> NewsletterSection:
        """
        Fill a section by category first; fall back to keyword-signal matching
        if the category alone doesn't reach max_posts.  Used for
        'Experiments & Builds' which may span multiple input categories.
        """
        cfg        = self._sec_cfg.get(section_key, {})
        limit      = int(cfg.get("max_posts", 3))
        categories = cfg.get("categories", [])
        signals    = [s.lower() for s in cfg.get("signals", [])]
        posts      = []

        # Pass 1: category match
        for p in ranked:
            if p.post_id in placed:
                continue
            if p.category_key in categories:
                posts.append(p)
                placed.add(p.post_id)
                if len(posts) >= limit:
                    break

        # Pass 2: keyword-signal fallback to fill remaining slots
        if len(posts) < limit and signals:
            for p in ranked:
                if p.post_id in placed:
                    continue
                searchable = f"{p.headline} {p.insight} {p.takeaway}".lower()
                if any(sig in searchable for sig in signals):
                    posts.append(p)
                    placed.add(p.post_id)
                    if len(posts) >= limit:
                        break

        return NewsletterSection(key=section_key, label=cfg.get("label", section_key), posts=posts)

    def _route_remainder(
        self,
        ranked:      list[SynthesizedPost],
        placed:      set[str],
        section_key: str,
    ) -> NewsletterSection:
        """
        Collect all remaining notable posts for the Quick Links section.
        Targets 5–10 posts; anything that meets min_score and isn't already
        placed qualifies.
        """
        cfg       = self._sec_cfg.get(section_key, {})
        limit     = int(cfg.get("max_posts", 10))
        min_score = float(cfg.get("min_score", 30.0))
        posts     = []
        for p in ranked:
            if p.post_id in placed:
                continue
            if p.composite_score >= min_score and p.category_key != "error":
                posts.append(p)
                placed.add(p.post_id)
                if len(posts) >= limit:
                    break
        return NewsletterSection(key=section_key, label=cfg.get("label", section_key), posts=posts)
