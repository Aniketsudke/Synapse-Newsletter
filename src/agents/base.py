from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal, Any

class AgentError(Exception):
    def __init__(self, agent_name: str, reason: str, recoverable: bool = True):
        super().__init__(f"[{agent_name}] {reason}")
        self.agent_name  = agent_name
        self.reason      = reason
        self.recoverable = recoverable  


@dataclass
class AgentResult:
    agent_name:     str
    stage:          int
    status:         Literal["success", "failed", "skipped", "partial"]
    message:        str
    duration_ms:    float
    output_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent":          self.agent_name,
            "stage":          self.stage,
            "status":         self.status,
            "message":        self.message,
            "duration_ms":    round(self.duration_ms, 1),
            "output_summary": self.output_summary,
        }


class BaseAgent(ABC):

    name:  str = "unnamed"
    stage: int = 0

    def run(self, context: "AgentContext") -> AgentResult: 
        start = time.perf_counter()
        try:
            summary = self._execute(context)
            duration = (time.perf_counter() - start) * 1000
            result = AgentResult(
                agent_name=self.name,
                stage=self.stage,
                status="success",
                message=summary.pop("_message", "Completed."),
                duration_ms=duration,
                output_summary=summary,
            )
        except AgentError as e:
            duration = (time.perf_counter() - start) * 1000
            result = AgentResult(
                agent_name=self.name,
                stage=self.stage,
                status="failed",
                message=str(e.reason),
                duration_ms=duration,
            )
            context.record_error(self.stage, self.name, e.reason, recoverable=e.recoverable)
            if not e.recoverable:
                raise
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            result = AgentResult(
                agent_name=self.name,
                stage=self.stage,
                status="failed",
                message=str(e),
                duration_ms=duration,
            )
            context.record_error(self.stage, self.name, str(e), recoverable=False)
            raise AgentError(self.name, str(e), recoverable=False) from e

        context.record_result(result)
        return result

    @abstractmethod
    def _execute(self, context: "AgentContext") -> dict[str, Any]:   
        ...
