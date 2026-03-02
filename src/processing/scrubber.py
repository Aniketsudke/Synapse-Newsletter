from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from src.constants.scrubber import (
    CLIENT_NAME_MAP,
    _CRED_PATTERNS,
    _FIN_PATTERNS,
    _PII_PATTERNS,
    _POLITICS_PATTERNS,
    _REVIEW_SIGNALS,
    _SEC_PATTERNS,
)


@dataclass
class ScrubResult:
    original_text:      str
    cleaned_text:       str
    redaction_log:      list[dict[str, str]] = field(default_factory=list)
    human_review_flags: list[str]            = field(default_factory=list)
    risk_level:         str                  = "low"   
    was_modified:       bool                 = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "cleaned_text":       self.cleaned_text,
            "was_modified":       self.was_modified,
            "risk_level":         self.risk_level,
            "redaction_log":      self.redaction_log,
            "human_review_flags": self.human_review_flags,
        }


class ContentScrubber:
    def __init__(
        self,
        client_map: dict[str, str] | None = None,
        extra_client_patterns: list[str] | None = None,
    ) -> None:
        self.client_map = {**CLIENT_NAME_MAP, **(client_map or {})}
        self._extra_clients = extra_client_patterns or []


    def scrub(self, post: dict[str, Any]) -> ScrubResult:
        body         = post.get("bodyText", "") or ""
        reply_bodies = [
            r.get("bodyText", "") or ""
            for r in post.get("replies", [])
        ]

        combined = body
        if reply_bodies:
            combined = body + "\n\n" + "\n\n".join(r for r in reply_bodies if r)

        result = self._scrub_text(combined)

        result.human_review_flags = list(dict.fromkeys(result.human_review_flags))
        return result

    def scrub_batch(self, posts: list[dict[str, Any]]) -> list[ScrubResult]:
        return [self.scrub(p) for p in posts]

    def _scrub_text(self, text: str) -> ScrubResult:
        if not text:
            return ScrubResult(original_text=text, cleaned_text=text)

        cleaned = text
        log: list[dict[str, str]] = []

        cleaned, client_log = self._scrub_client_names(cleaned)
        log.extend(client_log)

        cleaned, cred_log = self._apply_patterns(cleaned, _CRED_PATTERNS, "credential")
        log.extend(cred_log)

        cleaned, fin_log = self._apply_patterns(cleaned, _FIN_PATTERNS, "financial")
        log.extend(fin_log)

        cleaned, sec_log = self._apply_patterns(cleaned, _SEC_PATTERNS, "security")
        log.extend(sec_log)

        cleaned, pol_log = self._apply_patterns(cleaned, _POLITICS_PATTERNS, "politics")
        log.extend(pol_log)

        cleaned, pii_log = self._apply_patterns(cleaned, _PII_PATTERNS, "pii")
        log.extend(pii_log)

        flags = self._detect_review_flags(cleaned)

        was_modified = cleaned != text
        risk         = self._risk_level(log, flags)

        return ScrubResult(
            original_text=text,
            cleaned_text=cleaned,
            redaction_log=log,
            human_review_flags=flags,
            risk_level=risk,
            was_modified=was_modified,
        )

    # ── Pattern helpers ───────────────────────────────────────────────────────

    def _scrub_client_names(self, text: str) -> tuple[str, list[dict]]:
        log: list[dict] = []
        for name, label in self.client_map.items():
            pattern = re.compile(r'\b' + re.escape(name) + r'\b', re.IGNORECASE)
            if pattern.search(text):
                text = pattern.sub(label, text)
                log.append({
                    "category":    "client_name",
                    "matched":     name,
                    "replacement": label,
                })
        for pat in self._extra_clients:
            compiled = re.compile(pat, re.IGNORECASE)
            if compiled.search(text):
                text = compiled.sub("[Enterprise Client]", text)
                log.append({
                    "category":    "client_name",
                    "matched":     pat,
                    "replacement": "[Enterprise Client]",
                })
        return text, log

    @staticmethod
    def _apply_patterns(
        text: str,
        patterns: list[tuple[str, str]],
        category: str,
    ) -> tuple[str, list[dict]]:
        log: list[dict] = []
        for pattern_str, replacement in patterns:
            compiled = re.compile(pattern_str, re.IGNORECASE | re.MULTILINE)
            matches  = compiled.findall(text)
            if matches:
                text = compiled.sub(replacement, text)
                log.append({
                    "category":    category,
                    "pattern":     pattern_str[:80] + "…" if len(pattern_str) > 80 else pattern_str,
                    "replacement": replacement if len(replacement) < 60 else replacement[:57] + "…",
                    "match_count": str(len(matches)),
                })
        return text, log

    @staticmethod
    def _detect_review_flags(text: str) -> list[str]:
        flags: list[str] = []
        for pattern_str, label in _REVIEW_SIGNALS:
            if re.search(pattern_str, text, re.IGNORECASE):
                flags.append(label)
        return flags

    @staticmethod
    def _risk_level(log: list[dict], flags: list[str]) -> str:
        high_cats = {"credential", "security", "pii"}
        if any(e["category"] in high_cats for e in log):
            return "high"
        if log or flags:
            return "medium"
        return "low"
