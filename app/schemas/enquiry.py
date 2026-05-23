from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class ChannelEnum(str, Enum):
    whatsapp = "whatsapp"
    email = "email"
    call = "call"


class StatusEnum(str, Enum):
    open = "open"
    escalated = "escalated"
    closed = "closed"


# ── Request Schemas ──────────────────────────────────────────────────────────

class EnquiryCreate(BaseModel):
    channel: ChannelEnum = Field(..., example="whatsapp")
    customer_name: str = Field(..., min_length=1, max_length=100, example="Sarah M.")
    message: str = Field(..., min_length=1, example="Hi, I'd like to know about your pricing plans.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "channel": "whatsapp",
                    "customer_name": "Sarah M.",
                    "message": "Hi, I'd like to know about your pricing plans.",
                }
            ]
        }
    }


class FollowUpCreate(BaseModel):
    delay_minutes: int = Field(..., ge=1, le=10080, example=30, description="Delay in minutes before follow-up (max 7 days)")
    message_template: Optional[str] = Field(None, example="Hi {name}, just following up on your enquiry!")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "delay_minutes": 30,
                    "message_template": "Hi {name}, just following up on your enquiry!",
                }
            ]
        }
    }


class EscalateCreate(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500, example="Customer is very upset and demanding a manager.")

    model_config = {
        "json_schema_extra": {
            "examples": [
                {"reason": "Customer is very upset and demanding a manager."}
            ]
        }
    }


# ── Response Schemas ─────────────────────────────────────────────────────────

class EnquiryCreatedResponse(BaseModel):
    enquiry_id: str = Field(..., description="Unique enquiry ID — use this in all subsequent calls (/followup, /escalate, /history)")
    message: str = Field(..., example="Enquiry received. Processing in background.")


class EventOut(BaseModel):
    event_type: str
    detail: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class FollowUpOut(BaseModel):
    id: str
    delay_minutes: int
    message_template: Optional[str]
    scheduled_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class EnquiryHistoryResponse(BaseModel):
    id: str
    channel: str
    customer_name: str
    message: str
    status: str
    sop_matched: Optional[str]
    suggested_response: Optional[str]
    created_at: datetime
    updated_at: datetime
    timeline: List[EventOut]
    followups: List[FollowUpOut]

    model_config = {"from_attributes": True}


class FollowUpScheduledResponse(BaseModel):
    enquiry_id: str
    followup_id: str
    scheduled_at: datetime
    message: str


class EscalateResponse(BaseModel):
    enquiry_id: str
    status: str
    message: str


class HealthResponse(BaseModel):
    status: str
    database: str
    version: str = "1.0.0"