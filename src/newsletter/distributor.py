from __future__ import annotations

import json
import os
import smtplib
import textwrap
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any
from urllib import request as urllib_request
from urllib.error import URLError

from src.newsletter.assembler import AssembledNewsletter
from src.newsletter.state import NewsletterDraft, NewsletterStateManager

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_cfg() -> dict:
    from src.config.newsletter_config import get_newsletter_config
    return get_newsletter_config()


class DistributionResult:
    def __init__(self) -> None:
        self.channels: list[dict[str, Any]] = []

    def add(self, channel: str, success: bool, detail: str = "") -> None:
        self.channels.append({
            "channel": channel,
            "success": success,
            "detail":  detail,
            "ts":      datetime.now(timezone.utc).isoformat(),
        })

    @property
    def all_succeeded(self) -> bool:
        return bool(self.channels) and all(c["success"] for c in self.channels)

    def summary(self) -> str:
        return "\n".join(
            f"  {'✅' if c['success'] else '❌'} {c['channel']}: {c['detail']}"
            for c in self.channels
        ) or "  (no channels active)"


class NewsletterDistributor:

    def __init__(self) -> None:
        cfg             = _load_cfg()
        self._dist_cfg  = cfg.get("distribution", {})
        self._branding  = cfg.get("branding", {})
        self._out_cfg   = cfg.get("output", {})
        self._email_cfg = self._dist_cfg.get("email", {})
        self._teams_cfg = self._dist_cfg.get("teams", {})

    def distribute(
        self,
        draft:         NewsletterDraft,
        newsletter:    AssembledNewsletter,
        html_path:     Path,
        state_manager: NewsletterStateManager,
    ) -> DistributionResult:
        result     = DistributionResult()
        any_active = False

        if self._email_cfg.get("enabled", False):
            any_active = True
            self._send_email(newsletter, html_path, result)

        if self._teams_cfg.get("enabled", False):
            any_active = True
            self._post_to_teams(newsletter, result)

        if not any_active:
            info_path = self._save_distribution_info(newsletter, html_path)
            result.add("manual", True,
                       f"No active channels — distribution info saved to {info_path.name}")

        if result.all_succeeded or not any_active:
            state_manager.mark_sent(draft)

        return result

    def _send_email(
        self,
        newsletter: AssembledNewsletter,
        html_path:  Path,
        result:     DistributionResult,
    ) -> None:
        user = os.environ.get("SMTP_USER")
        pwd  = os.environ.get("SMTP_PASSWORD")
        if not user or not pwd:
            result.add("email", False, "SMTP_USER or SMTP_PASSWORD not set")
            return

        to_addrs = self._email_cfg.get("to_addresses", [])
        if not to_addrs:
            result.add("email", False, "No recipient addresses configured")
            return

        from_addr  = self._email_cfg.get("from_address", user)
        from_name  = self._email_cfg.get("from_name", "AI Synapse Newsletter")
        subject    = f"[AI Synapse] Issue {newsletter.issue_number} · {newsletter.issue_date}"
        html_body  = html_path.read_text(encoding="utf-8") if html_path.is_file() else ""

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = f"{from_name} <{from_addr}>"
        msg["To"]      = ", ".join(to_addrs)
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        try:
            host = self._email_cfg.get("smtp_host", "smtp.office365.com")
            port = int(self._email_cfg.get("smtp_port", 587))
            with smtplib.SMTP(host, port, timeout=30) as server:
                if self._email_cfg.get("use_tls", True):
                    server.starttls()
                server.login(user, pwd)
                server.sendmail(from_addr, to_addrs, msg.as_string())
            result.add("email", True, f"Sent to {len(to_addrs)} recipient(s)")
        except (smtplib.SMTPException, OSError) as e:
            result.add("email", False, str(e))

    def _post_to_teams(
        self,
        newsletter: AssembledNewsletter,
        result:     DistributionResult,
    ) -> None:
        url = os.environ.get("TEAMS_WEBHOOK_URL")
        if not url:
            result.add("teams", False, "TEAMS_WEBHOOK_URL not set")
            return

        summary = self._build_teams_summary(newsletter)
        card    = {
            "@type":      "MessageCard",
            "@context":   "https://schema.org/extensions",
            "themeColor": self._branding.get("accent_color", "0057A8").lstrip("#"),
            "summary":    f"AI Synapse Issue {newsletter.issue_number}",
            "sections":   [{
                "activityTitle":    f"AI Synapse · Issue {newsletter.issue_number}",
                "activitySubtitle": newsletter.issue_date,
                "text":             summary,
            }],
        }
        try:
            data = json.dumps(card).encode("utf-8")
            req  = urllib_request.Request(
                url, data=data, headers={"Content-Type": "application/json"}
            )
            with urllib_request.urlopen(req, timeout=15) as resp:
                ok = resp.status == 200
            result.add("teams", ok, "Posted" if ok else f"HTTP {resp.status}")
        except URLError as e:
            result.add("teams", False, str(e))

    def _save_distribution_info(
        self,
        newsletter: AssembledNewsletter,
        html_path:  Path,
    ) -> Path:
        appr_dir = PROJECT_ROOT / self._out_cfg.get(
            "approved_dir", "data/newsletters/approved"
        )
        appr_dir.mkdir(parents=True, exist_ok=True)
        info = appr_dir / f"issue_{newsletter.issue_number:03d}_distribution_info.json"
        info.write_text(
            json.dumps({
                "issue_number": newsletter.issue_number,
                "issue_date":   newsletter.issue_date,
                "html_file":    str(html_path),
                "status":       "ready_for_manual_send",
                "note":         "Send the html_file as the email body.",
            }, indent=2),
            encoding="utf-8",
        )
        return info

    def _build_teams_summary(self, newsletter: AssembledNewsletter) -> str:
        parts: list[str] = []
        for section in newsletter.sections:
            if section.is_empty or section.key == "quick_links":
                continue
            parts.append(f"**{section.label}** ({len(section.posts)})")
            for p in section.posts[:2]:
                parts.append(f"• {p.headline}")
        return textwrap.shorten("\n".join(parts), width=400, placeholder="…")
