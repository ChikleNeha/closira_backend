"""
SOP Matching Service
--------------------
Matches inbound enquiry messages to one of 5 predefined Standard Operating
Procedures using keyword scoring. No AI required — pure keyword logic.

SOPs defined:
  1. booking_enquiry     — appointment / scheduling requests
  2. pricing_question    — cost / pricing / quote requests
  3. complaint           — dissatisfied / complaint / refund language
  4. after_hours_message — messages received asking about availability / hours
  5. general_support     — help / support / issue / problem (catch-all support)

If no SOP scores above the threshold, returns None → triggers auto-escalation.
"""

from typing import Optional, Tuple

# Each SOP: (sop_name, suggested_response, keywords)
SOPS: list[tuple[str, str, list[str]]] = [
    (
        "booking_enquiry",
        "Thank you for reaching out! We'd be happy to schedule an appointment for you. "
        "Please share your preferred date and time, and we'll confirm availability shortly.",
        ["book", "booking", "appointment", "schedule", "slot", "reserve", "reservation", "meeting", "visit"],
    ),
    (
        "pricing_question",
        "Great question! Our pricing varies based on your requirements. "
        "Could you share a bit more about what you need? We'll send you a detailed quote within 24 hours.",
        ["price", "pricing", "cost", "how much", "rate", "rates", "quote", "plan", "plans", "charges", "fee", "fees", "package"],
    ),
    (
        "complaint",
        "We're truly sorry to hear about your experience. This is not the standard we hold ourselves to. "
        "A senior team member will reach out to you within the hour to resolve this personally.",
        ["complaint", "unhappy", "disappointed", "frustrated", "angry", "refund", "terrible", "horrible", "worst", "cheated", "fraud", "unacceptable"],
    ),
    (
        "after_hours_message",
        "Thank you for contacting us! Our team is currently unavailable but will get back to you "
        "at the start of the next business day. For urgent matters, please call our helpline.",
        ["after hours", "after-hours", "closed", "available", "hours", "timing", "timings", "when do you open", "working hours", "office hours"],
    ),
    (
        "general_support",
        "Thanks for reaching out! Our support team has received your message and will get back to you "
        "within 2 business hours with an update.",
        ["help", "support", "issue", "problem", "not working", "broken", "error", "trouble", "stuck", "need assistance", "question", "query"],
    ),
]

MATCH_THRESHOLD = 1  # Minimum keyword hits required to consider an SOP matched


def match_sop(message: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Returns (sop_name, suggested_response) if a match is found,
    or (None, None) if no SOP matches — caller should escalate.
    """
    message_lower = message.lower()
    best_sop: Optional[str] = None
    best_response: Optional[str] = None
    best_score = 0

    for sop_name, response, keywords in SOPS:
        score = sum(1 for kw in keywords if kw in message_lower)
        if score > best_score:
            best_score = score
            best_sop = sop_name
            best_response = response

    if best_score >= MATCH_THRESHOLD:
        return best_sop, best_response

    return None, None
