from __future__ import annotations
from typing import Any


CONFIG: dict[str, Any] = {

    "branding": {
        "name":         "AI Synapse",
        "tagline":      "Apexon AI Community · Signal Over Noise",
        "logo_url":     "https://apexon.com/assets/ai-synapse-logo.png",
        "accent_color": "#0057A8",   
        "bg_color":     "#F4F7FB",
        "text_color":   "#1A1A2E",
    },

    "issue": {
        "prefix": "Vol.",
        "start":  1,
    },

    "sections": {

        "editors_pick": {
            "label":     "Editor's Pick",
            "max_posts": 1,
            "source":    "top_score",
        },

        "applied_ai": {
            "label":      "Applied AI",
            "max_posts":  3,
            "source":     "category",
            "categories": ["success_story"],
        },

        "experiments_builds": {
            "label":     "Experiments & Builds",
            "max_posts": 3,
            "source":    "keyword_signals",
            "signals": [
                "experiment", "build", "prototype", "spike", "poc",
                "proof of concept", "testing", "exploring",
                "early results", "in progress",
            ],
        },

        "tools_frameworks": {
            "label":      "Tools & Frameworks",
            "max_posts":  3,
            "source":     "category",
            "categories": ["tool_review"],
        },

        "events_community": {
            "label":      "Events & Community",
            "max_posts":  10,
            "source":     "category",
            "categories": ["event"],
        },

        "quick_links": {
            "label":     "Quick Links",
            "min_posts": 5,   # MVP target: include at least 5 notable posts
            "max_posts": 10,  # cap at 10 to keep email scannable
            "source":    "remainder",
            "min_score": 30.0,
        },
    },
    "distribution": {
        "email": {
            "enabled":      False,         
            "smtp_host":    "smtp.office365.com",
            "smtp_port":    587,
            "use_tls":      True,
            "from_address": "ai-synapse@apexon.com",
            "from_name":    "AI Synapse Newsletter",
            "to_addresses": ["ai-community@apexon.com"],
        },
        "teams": {
            "enabled":          False,     
            "summary_max_chars": 400,
        },
    },

    "output": {
        "drafts_dir":   "data/newsletters/drafts",
        "approved_dir": "data/newsletters/approved",
        "sent_dir":     "data/newsletters/sent",
        "state_file":   "data/state/newsletter_state.json",
    },

    "review": {
        "mandatory":        True,    
        "auto_approve":     False,   
        "review_lead_days": 5,       
        "footer_contribution_link": "https://engage.cloud.microsoft/apexon-ai-community",
        "footer_feedback_link":     "https://forms.apexon.com/ai-synapse-feedback",
    },
}


def get_newsletter_config() -> dict[str, Any]:
    return CONFIG
