from datetime import datetime, timezone
import sys

def _parse_date(value: str, flag: str) -> datetime:
    try:
        return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
    except ValueError:
        print(f"[Utils][ERROR]: {flag} value '{value}' is not a valid ISO date.")
        sys.exit(1)