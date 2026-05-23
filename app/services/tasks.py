"""
Enquiry Background Task
-----------------------
Runs after a new enquiry is created. Handles:
  - SOP matching via keyword logic
  - Updating the enquiry record with matched SOP + suggested response
  - Auto-escalation if no SOP matches
  - Structured JSON logging at every step
"""

from sqlalchemy.orm import Session
from app.models.enquiry import Enquiry, EnquiryEvent
from app.services.sop import match_sop
from app.core.logging import get_logger
from datetime import datetime, timezone

logger = get_logger("closira.task")


def process_enquiry_task(enquiry_id: str, db: Session) -> None:
    """
    Background task: match SOP and update enquiry record.
    Called immediately after enquiry creation via FastAPI BackgroundTasks.
    """
    logger.info("task_started", extra={"enquiry_id": enquiry_id})

    enquiry = db.query(Enquiry).filter(Enquiry.id == enquiry_id).first()
    if not enquiry:
        logger.error("task_failed_enquiry_not_found", extra={"enquiry_id": enquiry_id})
        return

    sop_name, suggested_response = match_sop(enquiry.message)

    if sop_name:
        # SOP matched — update record
        enquiry.sop_matched = sop_name
        enquiry.suggested_response = suggested_response
        enquiry.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        db.add(EnquiryEvent(
            enquiry_id=enquiry_id,
            event_type="sop_matched",
            detail=f"Matched SOP: {sop_name}",
        ))

        logger.info(
            "sop_matched",
            extra={"enquiry_id": enquiry_id, "sop": sop_name},
        )
    else:
        # No SOP match — auto-escalate
        enquiry.status = "escalated"
        enquiry.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        db.add(EnquiryEvent(
            enquiry_id=enquiry_id,
            event_type="escalated",
            detail="Auto-escalated: no SOP matched inbound message.",
        ))

        logger.warning(
            "auto_escalation_triggered",
            extra={"enquiry_id": enquiry_id, "reason": "no_sop_match"},
        )

    db.add(EnquiryEvent(
        enquiry_id=enquiry_id,
        event_type="task_processed",
        detail="Background task completed.",
    ))

    db.commit()
    logger.info("task_completed", extra={"enquiry_id": enquiry_id})
