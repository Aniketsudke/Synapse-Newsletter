from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agents.base import BaseAgent, AgentError
from src.agents.context import AgentContext
from src.ingestion.data_parser import DataParser
from src.utils.date_parser import _parse_date

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_PATH    = PROJECT_ROOT / "data" / "raw" / "raw_data.json"


class IngestAgent(BaseAgent):
    name  = "IngestAgent"
    stage = 1

    def __init__(self, data_path: Path = DATA_PATH) -> None:
        self._data_path = data_path

    def _execute(self, context: AgentContext) -> dict[str, Any]:
        if not self._data_path.is_file():
            raise AgentError(
                self.name,
                f"[IngestAgent] Data file not found: {self._data_path}",
                recoverable=False,
            )

        since = _parse_date(context.config.since, "--since") if context.config.since else None
        until = _parse_date(context.config.until, "--until") if context.config.until else None

        parser = DataParser(self._data_path)
        posts  = parser.VivaDataParser(since=since, until=until)

        if not posts:
            raise AgentError(
                self.name,
                "[IngestAgent] No posts found for the given date filters.",
                recoverable=False,
            )

        context.posts = posts
        return {
            "_message":    f"[IngestAgent] Ingested {len(posts)} posts from {self._data_path.name}",
            "post_count":  len(posts),
            "data_file":   str(self._data_path),
            "date_filter": {"since": context.config.since, "until": context.config.until},
        }
