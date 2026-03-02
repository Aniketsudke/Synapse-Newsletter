from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.newsletter.assembler import AssembledNewsletter

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_cfg() -> dict:
    from src.config.newsletter_config import get_newsletter_config
    return get_newsletter_config()


# ─────────────────────────────────────────────────────────────────────────────
# Result
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class FormatterResult:
    html_path: Path
    json_path: Path
    is_draft:  bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "html_path": str(self.html_path),
            "json_path": str(self.json_path),
            "is_draft":  self.is_draft,
        }


# ─────────────────────────────────────────────────────────────────────────────
# HTML Template
# Manages all HTML email rendering. Edit this class to change the template.
# ─────────────────────────────────────────────────────────────────────────────

class NewsletterHtmlTemplate:
    """
    Single source of truth for the AI Synapse HTML email template.

    Section rendering strategy:
      - editors_pick  → full spotlight card (gradient, large type, takeaway block)
      - standard      → bordered cards with headline / insight / takeaway
      - quick_links   → compact scored-link table (score · headline · author)

    To customise the design, edit the constants below or override
    individual _section_*() methods.
    """

    # ── Design tokens ─────────────────────────────────────────────────────────
    ACCENT = "#0057A8"
    BG     = "#F4F7FB"
    CARD   = "#FFFFFF"
    TEXT   = "#1A1A2E"
    MUTED  = "#6B7280"
    BORDER = "#E5E7EB"
    WARN   = "#B91C1C"
    FONT   = "Arial, Helvetica, sans-serif"

    # ── Entry points ─────────────────────────────────────────────────────────

    def render(self, nl: AssembledNewsletter, is_draft: bool) -> str:
        b      = nl.branding
        name   = b.get("name", "AI Synapse")
        date_s = _fmt_date(nl.issue_date)
        year   = datetime.now(timezone.utc).year

        draft_banner = self._draft_banner() if is_draft else ""
        sections_html = "\n".join(
            self._section(s) for s in nl.sections if not s.is_empty
        )
        footer_html = self._footer(nl, year)

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta http-equiv="X-UA-Compatible" content="IE=edge">
  <title>{name} &middot; Vol.{nl.issue_number} &middot; {date_s}</title>
</head>
<body style="margin:0;padding:0;background:{self.BG};font-family:{self.FONT};">
<table width="100%" cellpadding="0" cellspacing="0" border="0"
       style="background:{self.BG};">
  <tr><td align="center" style="padding:32px 16px;">

    <table width="640" cellpadding="0" cellspacing="0" border="0"
           style="max-width:640px;width:100%;background:{self.CARD};
                  border-radius:12px;overflow:hidden;
                  box-shadow:0 4px 24px rgba(0,87,168,0.08);">

      {draft_banner}

      <!-- accent bar -->
      <tr><td style="background:{self.ACCENT};height:6px;"></td></tr>

      <!-- masthead -->
      <tr><td style="padding:36px 40px 24px;">
        <table width="100%" cellpadding="0" cellspacing="0"><tr>
          <td>
            <div style="font-size:26px;font-weight:900;color:{self.ACCENT};
                        letter-spacing:-0.5px;">{name}</div>
            <div style="font-size:13px;color:{self.MUTED};margin-top:4px;">
              {b.get("tagline", "Apexon AI Community · Signal Over Noise")}
            </div>
          </td>
          <td align="right" style="vertical-align:top;">
            <div style="font-size:12px;color:{self.MUTED};text-align:right;">
              <strong>Vol.{nl.issue_number}</strong><br>{date_s}
            </div>
          </td>
        </tr></table>
        <div style="margin-top:16px;font-size:14px;color:{self.TEXT};
                    border-top:2px solid {self.ACCENT};padding-top:16px;">
          <strong>{nl.total_posts} signal{'s' if nl.total_posts != 1 else ''} curated this issue.</strong>
        </div>
      </td></tr>

      {sections_html}

      {footer_html}

    </table>
  </td></tr>
</table>
</body>
</html>"""

    # ── Template sections ─────────────────────────────────────────────────────

    def _draft_banner(self) -> str:
        return (
            f'<tr><td align="center" style="background:{self.WARN};color:#fff;'
            f'font-family:{self.FONT};font-size:13px;font-weight:bold;'
            f'padding:10px 24px;letter-spacing:0.05em;">'
            f'DRAFT &mdash; PENDING EDITORIAL REVIEW &mdash; DO NOT DISTRIBUTE'
            f'</td></tr>'
        )

    def _section(self, section) -> str:
        if section.key == "editors_pick":
            return self._section_editors_pick(section)
        if section.key == "quick_links":
            return self._section_quick_links(section)
        return self._section_standard(section)

    def _section_editors_pick(self, section) -> str:
        """Full-width spotlight card for the top-scored post."""
        post        = section.posts[0]
        review_flag = self._review_flag_block(post) if post.human_review_required else ""
        risk_label  = f'Risk: {post.risk_level.upper()}'
        return f"""
      <tr><td style="padding:0 40px 8px;">
        <table width="100%" cellpadding="0" cellspacing="0">
          <tr><td style="padding:24px 0 12px;">
            <div style="font-size:11px;font-weight:700;letter-spacing:0.1em;
                        color:{self.ACCENT};text-transform:uppercase;">{_esc(section.label)}</div>
          </td></tr>
          <tr><td style="background:linear-gradient(135deg,{self.ACCENT}14,{self.BG});
                          border-left:5px solid {self.ACCENT};
                          border-radius:0 10px 10px 0;padding:24px;">
            <div style="font-size:20px;font-weight:800;color:{self.TEXT};
                        line-height:1.3;margin-bottom:12px;">{_esc(post.headline)}</div>
            <div style="font-size:14px;color:{self.TEXT};line-height:1.7;
                        margin-bottom:16px;">{_esc(post.insight)}</div>
            <div style="background:{self.ACCENT};border-radius:8px;
                        padding:14px 18px;color:#fff;font-size:13px;line-height:1.6;">
              <strong>Takeaway:</strong> {_esc(post.takeaway)}
            </div>
            {review_flag}
            <div style="margin-top:12px;font-size:12px;color:{self.MUTED};">
              {_esc(post.source_author)}
              &nbsp;&middot;&nbsp; Score: {round(post.composite_score)}/100
              &nbsp;&middot;&nbsp; {risk_label}
            </div>
          </td></tr>
        </table>
      </td></tr>"""

    def _section_standard(self, section) -> str:
        """Bordered cards for standard content sections."""
        cards = "\n".join(self._post_card(p) for p in section.posts)
        return f"""
      <tr><td style="padding:8px 40px;">
        <div style="font-size:11px;font-weight:700;letter-spacing:0.1em;
                    color:{self.ACCENT};text-transform:uppercase;
                    padding:20px 0 10px;border-top:1px solid {self.BORDER};">
          {_esc(section.label)}
        </div>
        {cards}
      </td></tr>"""

    def _post_card(self, post) -> str:
        review_flag = self._review_flag_inline(post) if post.human_review_required else ""
        return f"""
        <div style="border:1px solid {self.BORDER};border-radius:10px;
                    padding:18px;margin-bottom:12px;background:{self.CARD};">
          <div style="font-size:16px;font-weight:700;color:{self.TEXT};
                      margin-bottom:8px;">{_esc(post.headline)}</div>
          <div style="font-size:13px;color:{self.TEXT};line-height:1.7;
                      margin-bottom:10px;">{_esc(post.insight)}</div>
          <div style="background:{self.BG};border-radius:6px;
                      padding:10px 14px;font-size:12px;color:{self.TEXT};">
            <strong>Takeaway:</strong> {_esc(post.takeaway)}
          </div>
          {review_flag}
          <div style="margin-top:10px;font-size:11px;color:{self.MUTED};">
            {_esc(post.source_author)} &nbsp;&middot;&nbsp;
            Score: {round(post.composite_score)}/100
          </div>
        </div>"""

    def _section_quick_links(self, section) -> str:
        """Compact scored-link table. Target: 5–10 rows."""
        min_score = 30
        rows = "".join(
            f'<tr><td style="padding:6px 0;border-bottom:1px solid {self.BORDER};">'
            f'<table width="100%" cellpadding="0" cellspacing="0"><tr>'
            f'<td style="width:44px;vertical-align:middle;">'
            f'<span style="background:{self.ACCENT}18;color:{self.ACCENT};'
            f'padding:2px 7px;border-radius:4px;font-size:11px;font-weight:700;">'
            f'{round(p.composite_score)}</span></td>'
            f'<td style="font-size:13px;color:{self.TEXT};padding-left:10px;">'
            f'{_esc(p.headline)}</td>'
            f'<td style="font-size:11px;color:{self.MUTED};white-space:nowrap;'
            f'padding-left:8px;">{_esc(p.source_author)}</td>'
            f'</tr></table></td></tr>'
            for p in section.posts if p.composite_score >= min_score
        )
        count = sum(1 for p in section.posts if p.composite_score >= min_score)
        return f"""
      <tr><td style="padding:8px 40px 24px;">
        <div style="font-size:11px;font-weight:700;letter-spacing:0.1em;
                    color:{self.ACCENT};text-transform:uppercase;
                    padding:20px 0 10px;border-top:1px solid {self.BORDER};">
          {_esc(section.label)} ({count})
        </div>
        <table width="100%" cellpadding="0" cellspacing="0">{rows}</table>
      </td></tr>"""

    def _footer(self, nl: AssembledNewsletter, year: int) -> str:
        footer   = nl.footer
        contrib  = footer.get("contribution_link", "")
        feedback = footer.get("feedback_link", "")
        links = ""
        if contrib:
            links += f'<a href="{contrib}" style="color:#fff;">Contribute a post</a>&nbsp;&nbsp;|&nbsp;&nbsp;'
        if feedback:
            links += f'<a href="{feedback}" style="color:#fff;">Share feedback</a>'
        return f"""
      <tr><td style="background:{self.ACCENT};padding:24px 40px;">
        <table width="100%" cellpadding="0" cellspacing="0">
          <tr><td style="font-size:12px;color:#fff;opacity:0.9;">{links}</td></tr>
          <tr><td style="font-size:11px;color:#fff;opacity:0.6;padding-top:8px;">
            &copy; {year} Apexon Inc. &middot; Confidential &middot; Internal use only.
          </td></tr>
        </table>
      </td></tr>"""

    # ── Reusable flag snippets ─────────────────────────────────────────────

    def _review_flag_block(self, post) -> str:
        return (
            f'<div style="background:#FEF3C7;border-left:4px solid #F59E0B;'
            f'padding:8px 12px;font-size:12px;color:#92400E;margin-top:8px;">'
            f'Human review required before publishing</div>'
        )

    def _review_flag_inline(self, post) -> str:
        return (
            f'<div style="font-size:11px;color:{self.WARN};'
            f'font-weight:600;margin-top:6px;">Human review required</div>'
        )


class NewsletterFormatter:
    """
    Produces two output artefacts per issue:
      • HTML  (.html) — email-safe HTML rendered by NewsletterHtmlTemplate
      • JSON  (.json) — structured data for the API / frontend
    """

    def __init__(self) -> None:
        cfg             = _load_cfg()
        self._out_cfg   = cfg.get("output", {})
        self._branding  = cfg.get("branding", {})
        self._issue_cfg = cfg.get("issue", {})
        self._template  = NewsletterHtmlTemplate()

    def format_draft(self, newsletter: AssembledNewsletter) -> FormatterResult:
        return self._format(newsletter, is_draft=True)

    def format_approved(self, newsletter: AssembledNewsletter) -> FormatterResult:
        return self._format(newsletter, is_draft=False)

    def _format(self, nl: AssembledNewsletter, is_draft: bool) -> FormatterResult:
        subdir  = "drafts" if is_draft else "approved"
        dir_rel = self._out_cfg.get(f"{subdir}_dir", f"data/newsletters/{subdir}")
        out_dir = PROJECT_ROOT / dir_rel
        out_dir.mkdir(parents=True, exist_ok=True)

        base      = f"ai_synapse_issue_{nl.issue_number:03d}"
        html_path = out_dir / f"{base}.html"
        json_path = out_dir / f"{base}.json"

        html_path.write_text(self._template.render(nl, is_draft), encoding="utf-8")
        json_path.write_text(
            json.dumps(self._to_json(nl, is_draft), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        return FormatterResult(html_path=html_path, json_path=json_path, is_draft=is_draft)

    def _to_json(self, nl: AssembledNewsletter, is_draft: bool) -> dict[str, Any]:
        b      = nl.branding
        prefix = self._issue_cfg.get("prefix", "Vol.")
        return {
            "meta": {
                "issue_number": nl.issue_number,
                "issue_label":  f"{prefix}{nl.issue_number}",
                "issue_date":   nl.issue_date,
                "is_draft":     is_draft,
                "name":         b.get("name", "AI Synapse"),
                "tagline":      b.get("tagline", ""),
                "accent_color": b.get("accent_color", "#0057A8"),
                "total_posts":  nl.total_posts,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            },
            "sections": [
                {
                    "key":        s.key,
                    "label":      s.label,
                    "post_count": len(s.posts),
                    "posts": [
                        {
                            "post_id":               p.post_id,
                            "headline":              p.headline,
                            "insight":               p.insight,
                            "takeaway":              p.takeaway,
                            "category_label":        p.category_label,
                            "source_author":         p.source_author,
                            "composite_score":       round(p.composite_score, 1),
                            "synthesis_mode":        p.synthesis_mode,
                            "llm_provider":          p.llm_provider,
                            "risk_level":            p.risk_level,
                            "human_review_required": p.human_review_required,
                            "review_flags":          p.review_flags,
                        }
                        for p in s.posts
                    ],
                }
                for s in nl.sections
            ],
            "footer": nl.footer,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_date(iso_date: str) -> str:
    try:
        return datetime.fromisoformat(iso_date).strftime("%B %d, %Y")
    except ValueError:
        return iso_date


def _esc(s: str) -> str:
    """Minimal HTML-safe escaping for inline content."""
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
