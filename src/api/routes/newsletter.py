from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from src.api.schemas import (
    NewsletterSummary,
    ApproveRequest, RejectRequest,
    EditPostRequest, RemovePostRequest, RewriteSectionRequest,
    ScheduleRequest,
    DistributeResponse, StatusResponse,
)
from src.api.dependencies import get_state_manager, get_distributor
from src.newsletter.state import NewsletterStateManager

router = APIRouter(prefix="/newsletters", tags=["Newsletter"])



def _get_or_404(issue_number: int, sm: NewsletterStateManager):
    draft = sm.get_draft(issue_number)
    if not draft:
        raise HTTPException(404, detail=f"Issue #{issue_number} not found.")
    return draft

def _require_artifact(path_str: str | None, label: str) -> Path:
    if not path_str:
        raise HTTPException(404, detail=f"{label} not available — run the pipeline first.")
    p = Path(path_str)
    if not p.is_file():
        raise HTTPException(404, detail=f"{label} file missing on disk: {p.name}")
    return p

def _load_json_artifact(issue_number: int, sm: NewsletterStateManager) -> dict:
    draft = _get_or_404(issue_number, sm)
    path  = _require_artifact(draft.json_path, "JSON content")
    with path.open(encoding="utf-8") as f:
        return json.load(f)

def _save_json_artifact(issue_number: int, sm: NewsletterStateManager, data: dict) -> None:
    draft = _get_or_404(issue_number, sm)
    path  = _require_artifact(draft.json_path, "JSON content")
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)



@router.get("/", response_model=list[NewsletterSummary],
            summary="List all newsletter issues")
def list_newsletters(sm: NewsletterStateManager = Depends(get_state_manager)):
    drafts = sm.list_all()
    return [
        NewsletterSummary(
            issue_number=d.issue_number,
            status=d.status,
            created_at=d.created_at,
            updated_at=d.updated_at,
            html_path=d.html_path,
            publish_date=d.publish_date,
            review_deadline=d.review_deadline,
            days_until_deadline=d.days_until_deadline,
            is_overdue=d.is_overdue,
            approved_by=d.approved_by,
            sent_at=d.sent_at,
        )
        for d in sorted(drafts, key=lambda x: x.issue_number, reverse=True)
    ]


@router.get("/{issue_number}", summary="Get full issue state record")
def get_newsletter(
    issue_number: int,
    sm: NewsletterStateManager = Depends(get_state_manager),
):
    return _get_or_404(issue_number, sm).to_dict()


@router.get("/{issue_number}/content",
            summary="Get newsletter structured content (JSON for frontend renderer)")
def get_newsletter_content(
    issue_number: int,
    sm: NewsletterStateManager = Depends(get_state_manager),
):
    return _load_json_artifact(issue_number, sm)



@router.post("/{issue_number}/schedule", response_model=StatusResponse,
             summary="Set publish date — review deadline auto-computed (publish − 5 days)")
def schedule_newsletter(
    issue_number: int,
    req: ScheduleRequest,
    sm:  NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status == "sent":
        raise HTTPException(400, detail="Cannot reschedule a sent newsletter.")
    sm.set_publish_date(draft, req.publish_date)
    return StatusResponse(
        ok=True,
        message=(
            f"Issue #{issue_number} scheduled for {req.publish_date}. "
            f"Review deadline: {draft.review_deadline} "
            f"({draft.days_until_deadline} days away)."
        ),
    )


@router.post("/{issue_number}/sections/{section_key}/edit-post",
             response_model=StatusResponse,
             summary="Edit headline / insight / takeaway of a post in a section")
def edit_post(
    issue_number: int,
    section_key:  str,
    req:          EditPostRequest,
    sm:           NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status in ("sent",):
        raise HTTPException(400, "Cannot edit a sent newsletter.")

    data = _load_json_artifact(issue_number, sm)
    section = next((s for s in data.get("sections", []) if s["key"] == section_key), None)
    if not section:
        raise HTTPException(404, detail=f"Section '{section_key}' not found.")

    post = next((p for p in section.get("posts", []) if p["post_id"] == req.post_id), None)
    if not post:
        raise HTTPException(404, detail=f"Post '{req.post_id}' not in section '{section_key}'.")

    changed: list[str] = []
    for field in ("headline", "insight", "takeaway"):
        val = getattr(req, field, None)
        if val is not None:
            post[field] = val
            changed.append(field)

    if not changed:
        raise HTTPException(400, detail="No fields supplied to edit.")

    _save_json_artifact(issue_number, sm, data)
    sm.record_edit(draft, req.editor, section_key, "edit_post",
                   detail=f"post={req.post_id} fields={','.join(changed)}")

    return StatusResponse(
        ok=True,
        message=f"Post '{req.post_id}' updated in section '{section_key}' ({', '.join(changed)}).",
    )


@router.post("/{issue_number}/sections/{section_key}/remove-post",
             response_model=StatusResponse,
             summary="Remove a post from a section")
def remove_post(
    issue_number: int,
    section_key:  str,
    req:          RemovePostRequest,
    sm:           NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status in ("sent",):
        raise HTTPException(400, "Cannot edit a sent newsletter.")

    data    = _load_json_artifact(issue_number, sm)
    section = next((s for s in data.get("sections", []) if s["key"] == section_key), None)
    if not section:
        raise HTTPException(404, detail=f"Section '{section_key}' not found.")

    before = len(section["posts"])
    section["posts"] = [p for p in section["posts"] if p["post_id"] != req.post_id]
    if len(section["posts"]) == before:
        raise HTTPException(404, detail=f"Post '{req.post_id}' not found in '{section_key}'.")

    section["post_count"] = len(section["posts"])
    _save_json_artifact(issue_number, sm, data)
    sm.record_edit(draft, req.editor, section_key, "remove_post", detail=f"post={req.post_id}")

    return StatusResponse(
        ok=True,
        message=f"Post '{req.post_id}' removed from section '{section_key}'.",
    )


@router.post("/{issue_number}/sections/{section_key}/rewrite",
             response_model=StatusResponse,
             summary="Set the editorial intro text for a section")
def rewrite_section_intro(
    issue_number: int,
    section_key:  str,
    req:          RewriteSectionRequest,
    sm:           NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status in ("sent",):
        raise HTTPException(400, "Cannot edit a sent newsletter.")

    data    = _load_json_artifact(issue_number, sm)
    section = next((s for s in data.get("sections", []) if s["key"] == section_key), None)
    if not section:
        raise HTTPException(404, detail=f"Section '{section_key}' not found.")

    section["intro"] = req.intro_text
    _save_json_artifact(issue_number, sm, data)
    sm.record_edit(draft, req.editor, section_key, "rewrite_section",
                   detail=f"len={len(req.intro_text)}")

    return StatusResponse(
        ok=True,
        message=f"Intro text updated for section '{section_key}'.",
    )


@router.get("/{issue_number}/edits", summary="Get full edit audit trail for an issue")
def get_edit_log(
    issue_number: int,
    sm: NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    return {
        "issue_number": issue_number,
        "edit_count":   len(draft.edit_log),
        "edits":        draft.edit_log,
    }


@router.post("/{issue_number}/approve", response_model=StatusResponse,
             summary="Approve newsletter draft — queues for distribution")
def approve_newsletter(
    issue_number: int,
    req: ApproveRequest,
    sm:  NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status not in ("pending", "review"):
        raise HTTPException(
            400,
            detail=f"Cannot approve issue in '{draft.status}' status.",
        )
    sm.approve(draft, reviewer=req.reviewer, notes=req.notes)
    overdue = "⚠️ Approved after deadline. " if draft.is_overdue else ""
    return StatusResponse(
        ok=True,
        message=(
            f"{overdue}Issue #{issue_number} approved by {req.reviewer}. "
            f"Ready for distribution."
        ),
    )


@router.post("/{issue_number}/reject", response_model=StatusResponse,
             summary="Reject newsletter draft")
def reject_newsletter(
    issue_number: int,
    req: RejectRequest,
    sm:  NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status not in ("pending", "review"):
        raise HTTPException(
            400,
            detail=f"Cannot reject issue in '{draft.status}' status.",
        )
    sm.reject(draft, reason=req.reason)
    return StatusResponse(
        ok=True,
        message=f"Issue #{issue_number} rejected. Reason: {req.reason}",
    )


@router.post("/{issue_number}/distribute", response_model=DistributeResponse,
             summary="Distribute approved newsletter via configured channels")
async def distribute_newsletter(
    issue_number: int,
    sm:          NewsletterStateManager = Depends(get_state_manager),
    distributor                         = Depends(get_distributor),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status != "approved":
        raise HTTPException(
            400,
            detail=(
                f"Issue #{issue_number} must be 'approved' before distributing. "
                f"Current status: '{draft.status}'."
            ),
        )

    html_path = Path(draft.html_path) if draft.html_path else None
    if not html_path or not html_path.is_file():
        raise HTTPException(404, detail="HTML artefact not found — run the pipeline first.")

    result = distributor.distribute(
        draft=draft,
        newsletter=None,
        html_path=html_path,
        state_manager=sm,
    )

    return DistributeResponse(
        issue_number=issue_number,
        channels=result.channels,
        all_succeeded=result.all_succeeded,
    )


@router.delete("/{issue_number}", response_model=StatusResponse,
               summary="Archive a newsletter issue")
def archive_newsletter(
    issue_number: int,
    sm: NewsletterStateManager = Depends(get_state_manager),
):
    draft = _get_or_404(issue_number, sm)
    if draft.status == "sent":
        raise HTTPException(400, detail="Cannot archive a sent newsletter.")
    sm.reject(draft, reason="Archived via API")
    return StatusResponse(ok=True, message=f"Issue #{issue_number} archived.")
