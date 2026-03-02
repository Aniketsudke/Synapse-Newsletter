"""
newsletter/reviewer.py
-----------------------
Editorial Review Workflow
==========================

Presents the Markdown draft summary in the terminal and captures
an Approve / Reject / Skip decision, updating the state machine.

Two modes:
  1. CLI Interactive (manual)  — invoked via internal scripts if needed
  2. API review (default)      — approve/reject issued via FastAPI POST endpoints
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from src.newsletter.assembler import AssembledNewsletter
from src.newsletter.state import NewsletterDraft, NewsletterStateManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_cfg() -> dict:
    from src.config.newsletter_config import get_newsletter_config
    return get_newsletter_config()


class EditorialReviewer:

    def __init__(self) -> None:
        cfg              = _load_cfg()
        self._review_cfg = cfg.get("review", {})
        self._mandatory  = self._review_cfg.get("mandatory", True)
        self._auto       = self._review_cfg.get("auto_approve", False)

    def review(
        self,
        draft:         NewsletterDraft,
        newsletter:    AssembledNewsletter,
        state_manager: NewsletterStateManager,
        md_path:       Path,
    ) -> bool:
       
        state_manager.update_status(draft, "review")

        if self._auto:
            print("\n[Reviewer] ⚠️  AUTO-APPROVE active (review.auto_approve=true). "
                  "Never use in production.")
            state_manager.approve(draft, reviewer="auto", notes="auto-approved")
            return True

        return self._cli_review(draft, newsletter, state_manager, md_path)


    def _cli_review(
        self,
        draft:         NewsletterDraft,
        newsletter:    AssembledNewsletter,
        state_manager: NewsletterStateManager,
        md_path:       Path,
    ) -> bool:
        self._print_summary(newsletter, md_path)

        while True:
            print("\n" + "═" * 60)
            print("  EDITORIAL REVIEW")
            print("═" * 60)
            print("  [A] Approve — mark ready for distribution")
            print("  [R] Reject  — send back for rework")
            print("  [O] Open draft Markdown file")
            print("  [S] Skip    — decide later (stays in 'review')")
            print("═" * 60)

            choice = input("  Your choice: ").strip().upper()

            if choice == "A":
                reviewer = input("  Your name: ").strip() or "reviewer"
                notes    = input("  Notes (optional): ").strip()
                state_manager.approve(draft, reviewer=reviewer, notes=notes)
                print(f"\n  ✅ Issue {newsletter.issue_number} APPROVED by {reviewer}.")
                return True

            elif choice == "R":
                reason = input("  Rejection reason (required): ").strip()
                if not reason:
                    print("  ⚠️  A reason is required.")
                    continue
                state_manager.reject(draft, reason=reason)
                print(f"\n  ❌ Issue {newsletter.issue_number} REJECTED. Reason: {reason}")
                return False

            elif choice == "O":
                self._open_file(md_path)
                print(f"  Opened: {md_path}")

            elif choice == "S":
                print(f"\n  💾 Draft saved (status: review). Run again to complete.")
                return False

            else:
                print("  ⚠️  Invalid choice.")


    @staticmethod
    def _print_summary(newsletter: AssembledNewsletter, md_path: Path) -> None:
        print(f"\n{'═'*72}")
        print(f"  📰  AI SYNAPSE · Issue {newsletter.issue_number} · {newsletter.issue_date}")
        print(f"  Markdown draft: {md_path}")
        print(f"{'═'*72}\n")
        for section in newsletter.sections:
            if section.is_empty:
                print(f"  {section.label:<30} [empty]")
            else:
                print(f"  {section.label:<30} {len(section.posts)} post(s)")
                for p in section.posts:
                    risk = f"  ⚠️ {p.risk_level}" if p.risk_level != "low" else ""
                    flag = "  👁 REVIEW" if p.human_review_required else ""
                    print(f"       [{p.composite_score:4.1f}] {p.headline[:55]}{risk}{flag}")

        review_ct = sum(1 for s in newsletter.sections
                        for p in s.posts if p.human_review_required)
        if review_ct:
            print(f"\n  ⚠️  {review_ct} post(s) flagged — verify before approving.")

    @staticmethod
    def _open_file(path: Path) -> None:
        try:
            if sys.platform == "win32":
                subprocess.Popen(["notepad.exe", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception:
            pass
