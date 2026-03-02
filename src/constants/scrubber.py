CLIENT_NAME_MAP: dict[str, str] = {
    "walmart":          "a major retail enterprise",
    "target corp":      "a major retail enterprise",
    "amazon":           "a major technology company",
    "jpmorgan":         "a major financial institution",
    "jp morgan":        "a major financial institution",
    "goldman sachs":    "a major financial institution",
    "morgan stanley":   "a major financial institution",
    "unitedhealth":     "a major healthcare enterprise",
    "cigna":            "a major healthcare enterprise",
    "ford motor":       "a major automotive enterprise",
    "general motors":   "a major automotive enterprise",
    "boeing":           "a major aerospace enterprise",
    "lockheed":         "a major aerospace enterprise",
    "microsoft":        "a major technology company",
    "google":           "a major technology company",
    "meta":             "a major technology company",
    "apple inc":        "a major technology company",
    "nvidia":           "a major technology company",
    "salesforce":       "a major enterprise software company",
    "servicenow":       "a major enterprise software company",
    "workday":          "a major enterprise software company",
}

_CRED_PATTERNS: list[tuple[str, str]] = [
    (r'\bAKIA[0-9A-Z]{16}\b',                        "[AWS_KEY]"),
    (r'(?i)(aws_secret|secret[_\s]?key)\s*[=:]\s*\S{20,}', "[AWS_SECRET]"),
    (r'(?i)(api[_\s]?key|api[_\s]?token|access[_\s]?token|auth[_\s]?token)\s*[=:]\s*["\']?\S{16,}["\']?',
     "[API_KEY]"),
    (r'(?i)bearer\s+[A-Za-z0-9\-_\.]{20,}',          "[BEARER_TOKEN]"),
    (r'(?i)(password|passwd|pwd)\s*[=:]\s*["\']?\S{6,}["\']?', "[PASSWORD]"),
    (r'(?i)(mongodb|postgres|postgresql|mysql|redis|mssql|jdbc):\/\/[^\s"\'<>]+',
     "[CONNECTION_STRING]"),
    (r'-----BEGIN\s+(?:RSA\s+)?PRIVATE\s+KEY-----[\s\S]*?-----END\s+(?:RSA\s+)?PRIVATE\s+KEY-----',
     "[PRIVATE_KEY]"),
    (r'\bghp_[A-Za-z0-9]{36}\b',                     "[GITHUB_TOKEN]"),
    (r'\bglpat-[A-Za-z0-9\-_]{20,}\b',               "[GITLAB_TOKEN]"),
    (r'\beyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\b', "[JWT]"),
]

_FIN_PATTERNS: list[tuple[str, str]] = [
    (r'(?i)[$€£¥]\s*\d[\d,\.]*\s*(?:million|billion|thousand|[mMkKbB])\b',
     "a significant financial figure"),
    (r'(?i)\d[\d,\.]*\s*(?:million|billion|thousand)\s*(?:dollar|euro|pound|usd|eur|gbp)s?\b',
     "a significant financial figure"),
    (r'\$\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?',          "a significant financial figure"),
    (r'(?i)\b(\d{2,3})\s*%\s*(savings?|saved|reduction|reduced|improved?|increase[d]?|faster|cheaper|gain)\b',
     r"meaningful \2"),
    (r'(?i)\b(annual|monthly)?\s*(revenue|arr|mrr|deal[_\s]?size|contract[_\s]?value)\s*(?:of\s*)?\$?\d[\d,\.]*[mMkKbB]?\b',
     "a significant financial figure"),
    (r'(?i)saved?\s+\d+\s+hours?\s+(?:per\s+)?(?:week|month|year|sprint)',
     "achieved meaningful productivity gains"),
]


_SEC_PATTERNS: list[tuple[str, str]] = [
    (r'\bCVE-\d{4}-\d{4,7}\b',                       "[CVE]"),
    (r'\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b',
     "[INTERNAL_IP]"),
    (r'(?i)\b(?:srv|server|host|node|db|cache|worker|k8s|pod)-[a-z0-9\-]{3,}\.[a-z]{2,6}\b',
     "[INTERNAL_HOST]"),
    (r'(?i)\b(zero[- ]?day|exploit(?:ed|ing|s)?\s+CVE|RCE\s+vulnerability|SQL\s+injection\s+found|privilege\s+escalation)\b',
     "[SECURITY_DETAIL]"),
    (r'(?i)(kubectl\s+get\s+secret|k8s\s+secret|KUBE_TOKEN)\s*\S*', "[K8S_SECRET]"),
]


_POLITICS_PATTERNS: list[tuple[str, str]] = [
    (r'(?i)\b(laid\s+off|layoff[s]?|reduction[- ]in[- ]force|RIF|workforce\s+reduction|headcount\s+cut[s]?)\b',
     "[INTERNAL_DETAIL]"),
    (r'(?i)\b(reorg(?:aniz(?:ation|ing|ed))?|restructur(?:ing|ed|e)|team\s+merger|department\s+merg(?:ed|er))\b',
     "[INTERNAL_DETAIL]"),
    (r'(?i)\b(budget\s+cut[s]?|cost[- ]cut(?:ting)?|cost\s+reduction[s]?\s+(?:of|by)\s+\d)',
     "[INTERNAL_DETAIL]"),
    (r'(?i)\b(under\s+NDA|per\s+NDA|confidential\s+agreement|non[- ]disclosure)\b',
     "[INTERNAL_DETAIL]"),
    (r'(?i)\b(internal[\s-]only|do\s+not\s+share|not\s+for\s+distribution)\b',
     "[INTERNAL_DETAIL]"),
]


_PII_PATTERNS: list[tuple[str, str]] = [
    (r'\b[A-Za-z0-9._%+\-]+@(?!apexon\.com)[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b',
     "[EMAIL_REMOVED]"),
    (r'(?<!\d)(\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\d)',
     "[PHONE_REMOVED]"),
    (r'(?i)\b(emp(?:loyee)?[_\s]?id|badge[_\s]?id|staff[_\s]?id)[\s:=]+[A-Z0-9\-]{4,}\b',
     "[EMP_ID_REMOVED]"),
    (r'\b\d{3}-\d{2}-\d{4}\b',                       "[SSN_REMOVED]"),
]


_REVIEW_SIGNALS: list[tuple[str, str]] = [
    (r'(?i)\bclient\s+name[s]?\b',                    "possible client reference"),
    (r'(?i)\bconfidential\b',                         "confidential marker"),
    (r'(?i)\battorney[- ]client\b',                   "attorney-client privilege"),
    (r'(?i)\bproprietary\b',                          "proprietary reference"),
    (r'(?i)\btrade\s+secret[s]?\b',                   "trade secret reference"),
    (r'(?i)\bpending\s+patent[s]?\b',                 "patent-pending reference"),
    (r'(?i)\bpress\s+release\b',                      "press release — verify public"),
    (r'(?i)\bthe\s+wall\s+street\s+journal\b',        "media mention — verify"),
]
