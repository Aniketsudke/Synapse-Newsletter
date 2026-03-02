from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from src.api.schemas import PipelineRunRequest, PipelineRunResponse
from src.agents import Orchestrator, AgentContext, PipelineConfig
from src.agents.orchestrator import _build_result_payload

router = APIRouter(prefix="/pipeline", tags=["Pipeline"])


@router.post("/run/stream", summary="Run pipeline — SSE streaming")
async def run_pipeline_stream(req: PipelineRunRequest):
    config = PipelineConfig(
        threshold=req.threshold,
        top=req.top,
        since=req.since,
        until=req.until,
        assemble=req.assemble,
    )
    context      = AgentContext(config=config)
    orchestrator = Orchestrator()

    return StreamingResponse(
        orchestrator.run_stream(context),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/run", response_model=PipelineRunResponse,
             summary="Run pipeline — synchronous")
async def run_pipeline(req: PipelineRunRequest):
    config = PipelineConfig(
        threshold=req.threshold,
        top=req.top,
        since=req.since,
        until=req.until,
        assemble=req.assemble,
    )
    context      = AgentContext(config=config)
    orchestrator = Orchestrator()
    loop         = asyncio.get_event_loop()

    ctx = await loop.run_in_executor(None, lambda: orchestrator.run(context))

    if ctx.has_fatal_error():
        errors = [e["reason"] for e in ctx.error_log if not e["recoverable"]]
        raise HTTPException(status_code=500, detail="; ".join(errors))

    payload = _build_result_payload(ctx)

    return PipelineRunResponse(
        issue_number=ctx.issue_number or 0,
        status=ctx.review_status or "synthesized",
        stats={
            **ctx.score_stats,
            **ctx.scrub_stats,
            **ctx.synthesis_stats,
        },
        sections=payload.get("sections", {}),
        artifacts=ctx.artifacts.to_dict() if ctx.artifacts else None,
        message=(
            f"Issue #{ctx.issue_number} assembled and queued for review."
            if ctx.issue_number
            else "Pipeline complete (assembly skipped)."
        ),
    )



