from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException, Path
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone

from app.core.database import get_db
from app.core.logging import get_logger
from app.models.enquiry import Enquiry, EnquiryEvent, FollowUp
from app.schemas.enquiry import (
    EnquiryCreate,
    FollowUpCreate,
    EscalateCreate,
    EnquiryCreatedResponse,
    EnquiryHistoryResponse,
    FollowUpScheduledResponse,
    EscalateResponse,
)
from app.services.tasks import process_enquiry_task

router = APIRouter(prefix="/enquiry", tags=["Enquiry"])
logger = get_logger("closira.router")


# ── POST /enquiry ─────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=EnquiryCreatedResponse,
    status_code=202,
    summary="Create a new inbound customer enquiry",
    description=(
        "Accepts an inbound customer enquiry from WhatsApp, email, or call. "
        "Returns a job ID immediately without blocking. "
        "A background task then runs SOP matching and updates the record."
    ),
)
def create_enquiry(
    payload: EnquiryCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    enquiry = Enquiry(
        channel=payload.channel,
        customer_name=payload.customer_name,
        message=payload.message,
    )
    db.add(enquiry)
    db.flush()  # Get the ID before commit

    db.add(EnquiryEvent(
        enquiry_id=enquiry.id,
        event_type="created",
        detail=f"Enquiry received via {payload.channel.value} from {payload.customer_name}.",
    ))
    db.commit()

    logger.info(
        "enquiry_created",
        extra={
            "enquiry_id": enquiry.id,
            "channel": payload.channel,
            "customer": payload.customer_name,
        },
    )

    # Queue the background task — non-blocking
    background_tasks.add_task(process_enquiry_task, enquiry.id, db)

    return EnquiryCreatedResponse(
        enquiry_id=enquiry.id,
        message="Enquiry received. Processing in background.",
    )


# ── POST /enquiry/{id}/followup ───────────────────────────────────────────────

@router.post(
    "/{enquiry_id}/followup",
    response_model=FollowUpScheduledResponse,
    status_code=201,
    summary="Schedule a follow-up for an open enquiry",
    description=(
        "Schedules a follow-up for the specified enquiry after a given delay (in minutes). "
        "Only allowed for enquiries that are not already closed."
    ),
)
def schedule_followup(
    enquiry_id: str = Path(..., description="The enquiry ID returned from POST /enquiry"),
    payload: FollowUpCreate = ...,
    db: Session = Depends(get_db),
):
    enquiry = _get_enquiry_or_404(enquiry_id, db)

    if enquiry.status == "closed":
        raise HTTPException(
            status_code=409,
            detail="Cannot schedule a follow-up for a closed enquiry.",
        )

    scheduled_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=payload.delay_minutes)

    followup = FollowUp(
        enquiry_id=enquiry_id,
        delay_minutes=payload.delay_minutes,
        message_template=payload.message_template,
        scheduled_at=scheduled_at,
    )
    db.add(followup)

    db.add(EnquiryEvent(
        enquiry_id=enquiry_id,
        event_type="followup_scheduled",
        detail=f"Follow-up scheduled in {payload.delay_minutes} minute(s) at {scheduled_at.isoformat()}.",
    ))
    db.commit()
    db.refresh(followup)

    logger.info(
        "followup_scheduled",
        extra={"enquiry_id": enquiry_id, "delay_minutes": payload.delay_minutes},
    )

    return FollowUpScheduledResponse(
        enquiry_id=enquiry_id,
        followup_id=followup.id,
        scheduled_at=scheduled_at,
        message=f"Follow-up scheduled for {payload.delay_minutes} minute(s) from now.",
    )


# ── POST /enquiry/{id}/escalate ───────────────────────────────────────────────

@router.post(
    "/{enquiry_id}/escalate",
    response_model=EscalateResponse,
    status_code=200,
    summary="Escalate an enquiry to a human agent",
    description=(
        "Marks the enquiry as escalated and records the reason. "
        "Already-escalated enquiries will return a 409 to avoid duplicate escalations."
    ),
)
def escalate_enquiry(
    enquiry_id: str = Path(..., description="The enquiry ID returned from POST /enquiry"),
    payload: EscalateCreate = ...,
    db: Session = Depends(get_db),
):
    enquiry = _get_enquiry_or_404(enquiry_id, db)

    if enquiry.status == "escalated":
        raise HTTPException(
            status_code=409,
            detail="Enquiry is already escalated.",
        )

    if enquiry.status == "closed":
        raise HTTPException(
            status_code=409,
            detail="Cannot escalate a closed enquiry.",
        )

    enquiry.status = "escalated"
    enquiry.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

    db.add(EnquiryEvent(
        enquiry_id=enquiry_id,
        event_type="escalated",
        detail=f"Manually escalated. Reason: {payload.reason}",
    ))
    db.commit()

    logger.warning(
        "escalation_triggered",
        extra={"enquiry_id": enquiry_id, "reason": payload.reason},
    )

    return EscalateResponse(
        enquiry_id=enquiry_id,
        status="escalated",
        message="Enquiry has been escalated to a human agent.",
    )


# ── GET /enquiry/{id}/history ─────────────────────────────────────────────────

@router.get(
    "/{enquiry_id}/history",
    response_model=EnquiryHistoryResponse,
    summary="Get full conversation history and status timeline",
    description=(
        "Returns the complete record for an enquiry: original message, current status, "
        "matched SOP, suggested response, all timeline events, and any scheduled follow-ups."
    ),
)
def get_enquiry_history(
    enquiry_id: str = Path(..., description="The enquiry ID returned from POST /enquiry"),
    db: Session = Depends(get_db),
):
    enquiry = _get_enquiry_or_404(enquiry_id, db)

    return EnquiryHistoryResponse(
        id=enquiry.id,
        channel=enquiry.channel,
        customer_name=enquiry.customer_name,
        message=enquiry.message,
        status=enquiry.status,
        sop_matched=enquiry.sop_matched,
        suggested_response=enquiry.suggested_response,
        created_at=enquiry.created_at,
        updated_at=enquiry.updated_at,
        timeline=enquiry.events,
        followups=enquiry.followups,
    )


# ── Helper ────────────────────────────────────────────────────────────────────

def _get_enquiry_or_404(enquiry_id: str, db: Session) -> Enquiry:
    enquiry = db.query(Enquiry).filter(Enquiry.id == enquiry_id).first()
    if not enquiry:
        raise HTTPException(status_code=404, detail=f"Enquiry '{enquiry_id}' not found.")
    return enquiry