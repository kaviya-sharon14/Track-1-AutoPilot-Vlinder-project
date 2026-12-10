"""Pydantic models and enums for ApplyPilot."""

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class OpportunityType(str, Enum):
    JOB = "job"
    HACKATHON = "hackathon"


class OpportunityStatus(str, Enum):
    APPLIED = "Applied"
    REGISTERED = "Registered"
    SHORTLISTED = "Shortlisted"
    ROUND_SCHEDULED = "Round Scheduled"
    SUBMITTED = "Submitted"
    COMPLETED = "Completed"
    SELECTED = "Selected"
    REJECTED = "Rejected"
    NO_RESPONSE = "No Response"


class ExtractedOpportunity(BaseModel):
    """Strict JSON schema returned by the LLM extractor."""

    type: OpportunityType = OpportunityType.JOB
    company: str = Field(default="", description="Company or hackathon/event name")
    role: str = Field(default="", description="Job role or hackathon track/title")
    location: str = Field(default="", description="Job or event location (city, Remote, Hybrid)")
    platform: str = Field(default="", description="Source platform (LinkedIn, Naukri, Unstop, etc.)")
    link: str = Field(default="", description="Application or event URL")
    status: OpportunityStatus = OpportunityStatus.APPLIED
    round: str = Field(default="", description="Current round name or number")
    next_step: str = Field(default="", description="Next required action")
    due_at: str = Field(default="", description="ISO-8601 date/time if explicitly stated, else empty")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    summary: str = Field(default="", description="Short summary of the update or posting")
    is_relevant: bool = Field(default=True, description="False if spam or unrelated")


class OpportunityCreate(BaseModel):
    type: OpportunityType = OpportunityType.JOB
    company: str
    role: str = ""
    location: str = ""
    platform: str = ""
    link: str = ""
    status: OpportunityStatus = OpportunityStatus.APPLIED
    round: str = ""
    next_step: str = ""
    due_at: str = ""
    calendar_event_id: str = ""
    is_demo: bool = False


class Opportunity(OpportunityCreate):
    id: int
    created_at: str
    updated_at: str


class UpdateRecord(BaseModel):
    id: int
    opportunity_id: int
    source: str
    source_message_id: str
    summary: str
    created_at: str


class Reminder(BaseModel):
    id: int
    opportunity_id: int
    remind_at: str
    kind: str
    sent_at: Optional[str] = None


class PendingQuestion(BaseModel):
    id: int
    payload: str
    question: str
    answer: Optional[str] = None
    created_at: str


class AuditLogEntry(BaseModel):
    id: int
    timestamp: str
    actor: str
    action: str
    input_summary: str
    decision: str
    reason: str
    result: str
