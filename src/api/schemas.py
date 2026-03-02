from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field



class PipelineRunRequest(BaseModel):
    threshold: float      = Field(40.0, ge=0, le=100,
                                   description="Minimum composite score (0–100)")
    top:       int | None = Field(None, ge=1,
                                   description="Cap the number of posts processed")
    since:     str | None = Field(None, description="ISO date filter e.g. 2026-02-01")
    until:     str | None = Field(None, description="ISO date filter e.g. 2026-02-28")
    assemble:  bool       = Field(True,  description="Assemble newsletter after synthesis")

class PipelineRunResponse(BaseModel):
    issue_number:  int
    status:        str
    stats:         dict[str, Any]
    sections:      dict[str, Any]
    artifacts:     dict[str, Any] | None = None
    message:       str



class NewsletterSummary(BaseModel):
    issue_number:        int
    status:              str
    created_at:          str
    updated_at:          str
    html_path:           str | None = None
    publish_date:        str | None = None
    review_deadline:     str | None = None
    days_until_deadline: int | None = None
    is_overdue:          bool       = False
    approved_by:         str | None = None
    sent_at:             str | None = None



class ApproveRequest(BaseModel):
    reviewer: str = Field(..., min_length=1, description="Name of the reviewer approving")
    notes:    str = Field("",               description="Optional editorial notes")

class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=1, description="Reason for rejecting the draft")



class EditPostRequest(BaseModel):
    post_id:   str         = Field(..., description="ID of the post to edit")
    headline:  str | None  = Field(None, description="Override post headline")
    insight:   str | None  = Field(None, description="Override post insight paragraph")
    takeaway:  str | None  = Field(None, description="Override post takeaway line")
    editor:    str         = Field("editor", description="Name of the editor making the change")

class RemovePostRequest(BaseModel):
    post_id: str = Field(..., description="ID of the post to remove from this section")
    editor:  str = Field("editor", description="Name of the editor making the change")

class RewriteSectionRequest(BaseModel):
    intro_text: str = Field(..., min_length=1, description="Replacement intro text for the section")
    editor:     str = Field("editor", description="Name of the editor making the change")

class ScheduleRequest(BaseModel):
    publish_date: str = Field(
        ...,
        description="ISO date the newsletter should be distributed, e.g. 2026-03-03",
    )


class DistributeResponse(BaseModel):
    issue_number:  int
    channels:      list[dict[str, Any]]
    all_succeeded: bool



class StatusResponse(BaseModel):
    ok:      bool
    message: str
