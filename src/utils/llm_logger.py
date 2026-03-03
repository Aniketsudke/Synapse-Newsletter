import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

def log_llm_call(
    provider: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    response_text: str,
    prompt_tokens: int,
    output_tokens: int,
    latency_ms: int
) -> None:
    """
    Logs an LLM call to data/log/llm_responses.jsonl.
    """
    try:
        # Resolve path relative to project root
        project_root = Path(__file__).resolve().parent.parent.parent
        log_dir = project_root / "data" / "log"
        log_dir.mkdir(parents=True, exist_ok=True)
        
        log_file = log_dir / "llm_responses.jsonl"
        
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "provider": provider,
            "model": model,
            "prompts": {
                "system": system_prompt,
                "user": user_prompt
            },
            "response": response_text,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": output_tokens,
                "total_tokens": prompt_tokens + output_tokens
            },
            "latency_ms": latency_ms
        }
        
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as e:
        # Fail silently to avoid breaking the core flow if logging fails
        print(f"[LLM_LOGGER][ERROR] Failed to log LLM call: {e}")
