from __future__ import annotations
from typing import Any

CONFIG: dict[str, Any] = {

    "llm": {
        "provider": "openai",

        "openai": {
            "model":               "gpt-5-mini",   
            "timeout_seconds":     20,               
            "retry_attempts":      2,                
            "retry_delay_seconds": 1,
        },

        "stub": {
            "enabled": True,
        },
    },

    "agents": {
        "scoring": {
            "temperature": 1.0,    
            "max_tokens":  1024,    
        },
        "scrub": {
            "temperature": 1.0,    
            "max_tokens":  1024,    
        },
        "synthesis": {
            "temperature": 1.0,    
            "max_tokens":  2048,    
        },
    },

    "synthesis": {
        "max_input_chars":    1500,   
        "flag_high_risk":     True,
        "llm_score_threshold": 0.0,
        "expected_keys":      ["headline", "insight", "takeaway"],
    },
}


def get_llm_config() -> dict[str, Any]:
    return CONFIG
