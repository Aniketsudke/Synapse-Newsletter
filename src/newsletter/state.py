from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

PROJECT_ROOT  = Path(__file__).resolve().parent.parent.parent
STATE_FILE    = PROJECT_ROOT / "data" / "state" / "newsletter_state.json"
COUNTER_FILE  = PROJECT_ROOT / "data" / "state" / "issue_counter.json"

VALID_STATUSES = {"pending", "review", "approved", "rejected", "sent"}

REVIEW_LEAD_DAYS = 5

@dataclass
class NewsletterDraft:
    issue_number:    int
    status:          str           
    created_at:      str
    updated_at:      str

    html_path:        str | None  = None
    json_path:        str | None  = None

    publish_date:    str | None  = None   
    review_deadline: str | None  = None   

    approved_by:     str | None  = None
    approved_at:     str | None  = None
    rejected_reason: str | None  = None
    sent_at:         str | None  = None

    reviewer_notes:  str         = ""
    post_ids:        list[str]   = field(default_factory=list)
    edit_log:        list[dict]  = field(default_factory=list)   

    @property
    def days_until_deadline(self) -> int | None:
        if not self.review_deadline:
            return None
        try:
            deadline = datetime.fromisoformat(self.review_deadline).date()
            today    = datetime.now(timezone.utc).date()
            return (deadline - today).days
        except ValueError:
            return None

    @property
    def is_overdue(self) -> bool:
        days = self.days_until_deadline
        return days is not None and days < 0

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["days_until_deadline"] = self.days_until_deadline
        d["is_overdue"]          = self.is_overdue
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "NewsletterDraft":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})

class NewsletterStateManager:

    def __init__(
        self,
        state_file:   Path = STATE_FILE,
        counter_file: Path = COUNTER_FILE,
    ) -> None:
        self._state_file   = state_file
        self._counter_file = counter_file
        self._state_file.parent.mkdir(parents=True, exist_ok=True)


    def next_issue_number(self) -> int:
        data    = self._load_json(self._counter_file, default={"current": 0})
        current = data.get("current", 0) + 1
        data["current"] = current
        self._save_json(self._counter_file, data)
        return current

    def peek_issue_number(self) -> int:
        data = self._load_json(self._counter_file, default={"current": 0})
        return data.get("current", 0) + 1


    def create_draft(self, issue_number: int, post_ids: list[str]) -> NewsletterDraft:
        now   = _now_iso()
        draft = NewsletterDraft(
            issue_number=issue_number,
            status="pending",
            created_at=now,
            updated_at=now,
            post_ids=post_ids,
        )
        self._save_draft(draft)
        return draft

    def get_draft(self, issue_number: int) -> NewsletterDraft | None:
        state = self._load_all()
        key   = str(issue_number)
        if key not in state:
            return None
        return NewsletterDraft.from_dict(state[key])

    def update_status(
        self,
        draft:  NewsletterDraft,
        status: str,
        **kwargs: Any,
    ) -> NewsletterDraft:
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Must be one of {VALID_STATUSES}")
        draft.status     = status
        draft.updated_at = _now_iso()
        for k, v in kwargs.items():
            setattr(draft, k, v)
        self._save_draft(draft)
        return draft

    def set_artifacts(self, draft: NewsletterDraft, **paths: str | None) -> NewsletterDraft:

        for k, v in paths.items():
            if hasattr(draft, k):
                setattr(draft, k, v)
        draft.updated_at = _now_iso()
        self._save_draft(draft)
        return draft


    def set_publish_date(
        self,
        draft:        NewsletterDraft,
        publish_date: str,
        lead_days:    int = REVIEW_LEAD_DAYS,
    ) -> NewsletterDraft:
        try:
            pub_dt   = datetime.fromisoformat(publish_date)
            deadline = (pub_dt - timedelta(days=lead_days)).date().isoformat()
        except ValueError:
            deadline = None

        draft.publish_date    = publish_date
        draft.review_deadline = deadline
        draft.updated_at      = _now_iso()
        self._save_draft(draft)
        return draft

    def approve(self, draft: NewsletterDraft, reviewer: str, notes: str = "") -> NewsletterDraft:
        return self.update_status(
            draft, "approved",
            approved_by=reviewer,
            approved_at=_now_iso(),
            reviewer_notes=notes,
        )

    def reject(self, draft: NewsletterDraft, reason: str) -> NewsletterDraft:
        return self.update_status(draft, "rejected", rejected_reason=reason)

    def mark_sent(self, draft: NewsletterDraft) -> NewsletterDraft:
        return self.update_status(draft, "sent", sent_at=_now_iso())

    def record_edit(
        self,
        draft:      NewsletterDraft,
        editor:     str,
        section:    str,
        action:     str,   # "edit_post" | "remove_post" | "rewrite_section"
        detail:     str = "",
    ) -> NewsletterDraft:
        entry = {
            "editor":    editor,
            "section":   section,
            "action":    action,
            "detail":    detail,
            "timestamp": _now_iso(),
        }
        draft.edit_log.append(entry)
        draft.updated_at = _now_iso()
        self._save_draft(draft)
        return draft

    def list_all(self) -> list[NewsletterDraft]:
        state = self._load_all()
        return [NewsletterDraft.from_dict(v) for v in state.values()]


    def _save_draft(self, draft: NewsletterDraft) -> None:
        state = self._load_all()
        state[str(draft.issue_number)] = draft.to_dict()
        self._save_json(self._state_file, state)

    def _load_all(self) -> dict:
        return self._load_json(self._state_file, default={})

    @staticmethod
    def _load_json(path: Path, default: Any = None) -> Any:
        if path.is_file():
            with path.open(encoding="utf-8") as f:
                return json.load(f)
        return default if default is not None else {}

    @staticmethod
    def _save_json(path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
