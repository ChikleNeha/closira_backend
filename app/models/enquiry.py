from datetime import datetime, timezone
from sqlalchemy import Column, String, Text, DateTime, ForeignKey, Integer
from sqlalchemy.orm import relationship
from app.core.database import Base
import uuid


def generate_id():
    return str(uuid.uuid4())


class Enquiry(Base):
    __tablename__ = "enquiries"

    id = Column(String, primary_key=True, default=generate_id)
    channel = Column(String, nullable=False)           # whatsapp | email | call
    customer_name = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String, default="open")            # open | escalated | closed
    sop_matched = Column(String, nullable=True)
    suggested_response = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    events = relationship("EnquiryEvent", back_populates="enquiry", order_by="EnquiryEvent.created_at")
    followups = relationship("FollowUp", back_populates="enquiry")


class EnquiryEvent(Base):
    __tablename__ = "enquiry_events"

    id = Column(String, primary_key=True, default=generate_id)
    enquiry_id = Column(String, ForeignKey("enquiries.id"), nullable=False)
    event_type = Column(String, nullable=False)        # created | sop_matched | escalated | followup_scheduled | task_processed
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    enquiry = relationship("Enquiry", back_populates="events")


class FollowUp(Base):
    __tablename__ = "followups"

    id = Column(String, primary_key=True, default=generate_id)
    enquiry_id = Column(String, ForeignKey("enquiries.id"), nullable=False)
    delay_minutes = Column(Integer, nullable=False)
    message_template = Column(Text, nullable=True)
    scheduled_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    enquiry = relationship("Enquiry", back_populates="followups")
