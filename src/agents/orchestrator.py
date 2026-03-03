from __future__ import annotations

import json
from typing import AsyncGenerator, Callable

from src.agents.base import AgentError, AgentResult, BaseAgent
from src.agents.context import AgentContext, PipelineConfig
from src.agents.ingest_agent import IngestAgent
from src.agents.scoring_agent import ScoringAgent
from src.agents.scrub_agent import ScrubAgent
from src.agents.synthesis_agent import SynthesisAgent
from src.agents.assembly_agent import AssemblyAgent
from src.agents.review_agent import ReviewAgent

class Orchestrator:

    STAGE_LABELS = {
        1: "Scanning Viva Engage posts…",
        2: "Scoring by impact, reusability, and novelty…",
        3: "Auto-scrubbing sensitive content…",
        4: "Distilling insights via LLM synthesis…",
        5: "Assembling newsletter sections…",
        6: "Routing draft for editorial review…",
    }

    def __init__(self) -> None:
        self._agents: list[BaseAgent] = [
            IngestAgent(),
            ScoringAgent(),
            ScrubAgent(),
            # SynthesisAgent(),
            # AssemblyAgent(),
            # ReviewAgent(),
        ]


    def run(self, context: AgentContext) -> AgentContext:
       
        for agent in self._agents:
            if context.has_fatal_error():
                break
            try:
                result = agent.run(context)
                _log_result(result)
            except AgentError as e:
                _log_error(agent, e)
                if not e.recoverable:
                    break

        return context


    async def run_stream(
        self,
        context: AgentContext,
    ) -> AsyncGenerator[str, None]:
        
        import asyncio
        loop = asyncio.get_event_loop()

        for agent in self._agents:
            if context.has_fatal_error():
                yield _sse("error", {
                    "step":    agent.stage,
                    "agent":   agent.name,
                    "message": "[Orchestrator]Pipeline aborted due to earlier fatal error.",
                })
                break

            yield _sse("progress", {
                "step":   agent.stage,
                "label":  self.STAGE_LABELS.get(agent.stage, agent.name),
                "status": "running",
                "agent":  agent.name,
            })

            try:
                result: AgentResult = await loop.run_in_executor(
                    None, lambda a=agent: a.run(context)
                )

                yield _sse("progress", {
                    "step":           result.stage,
                    "label":          result.message,
                    "status":         result.status,
                    "agent":          result.agent_name,
                    "duration_ms":    result.duration_ms,
                    "output_summary": result.output_summary,
                })

            except AgentError as e:
                yield _sse("error", {
                    "step":        agent.stage,
                    "agent":       agent.name,
                    "message":     e.reason,
                    "recoverable": e.recoverable,
                })
                if not e.recoverable:
                    break

        yield _sse("result", _build_result_payload(context))

    @classmethod
    def from_config(cls, **config_kwargs) -> tuple["Orchestrator", AgentContext]:
        config  = PipelineConfig(**config_kwargs)
        context = AgentContext(config=config)
        return cls(), context



def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _build_result_payload(ctx: AgentContext) -> dict:
    payload = ctx.to_summary()
    if ctx.newsletter:
        payload["sections"] = {
            s.key: {
                "label":      s.label,
                "post_count": len(s.posts),
                "posts": [
                    {
                        "post_id":               p.post_id,
                        "headline":              p.headline,
                        "insight":               p.insight,
                        "takeaway":              p.takeaway,
                        "source_author":         p.source_author,
                        "composite_score":       round(p.composite_score, 1),
                        "category_label":        p.category_label,
                        "risk_level":            p.risk_level,
                        "human_review_required": p.human_review_required,
                    }
                    for p in s.posts
                ],
            }
            for s in ctx.newsletter.sections
        }
    return payload


def _log_result(result: AgentResult) -> None:
    icon = "✅" if result.status == "success" else "⚠️"
    print(
        f"  {icon} [{result.stage}] {result.agent_name:<20} "
        f"{result.duration_ms:.0f}ms — {result.message}"
    )


def _log_error(agent: BaseAgent, error: AgentError) -> None:
    print(
        f"  ❌ [{agent.stage}] {agent.name:<20} FAILED — {error.reason} "
        f"({'fatal' if not error.recoverable else 'recoverable'})"
    )
