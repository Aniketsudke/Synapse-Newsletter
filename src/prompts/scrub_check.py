SCRUB_CHECK = r"""Layer-2 compliance review. Regex already ran (Layer-1). Catch ONLY what regex misses.

FLAG OR REDACT:
- Client names as initials, codenames, or indirect refs ("our biggest retail client", "the JPM project")
- Financial figures in words ("eight-figure deal", "half a billion ARR", "saved two weeks/sprint")
- Personnel-sensitive language ("team affected last quarter", "after the recent reorg")
- Implied PII ("only female VP in that division")
- Security context not caught by regex ("found a way around their auth layer")
- Legal/regulatory exposure ("similar to what the FTC investigated")

RULES: Minimum change only · Replace exact phrase, not surrounding text · Doubt → flag, don't redact · Generic words ("client", "team") alone are NOT flags

Category={category} · Layer-1 risk={risk_level} · Layer-1 redactions={redaction_summary}
<POST>{scrubbed_text}</POST>

ONLY valid JSON:
{{"is_safe":<true|false>,"redactions":[{{"match":"<exact phrase>","replacement":"<generalised>","category":"<client_name|financial|pii|security|politics|legal>","reason":"<why>"}}],"review_flags":["<concern>"],"revised_text":"<full text with redactions applied, empty string if none>"}}"""
