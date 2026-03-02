from __future__ import annotations
from functools import lru_cache

from src.newsletter.state import NewsletterStateManager
from src.newsletter.distributor import NewsletterDistributor


@lru_cache(maxsize=1)
def get_state_manager() -> NewsletterStateManager:
    return NewsletterStateManager()


@lru_cache(maxsize=1)
def get_distributor() -> NewsletterDistributor:
    return NewsletterDistributor()
