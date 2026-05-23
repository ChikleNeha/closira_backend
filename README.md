# Closira Enquiry API

A lightweight backend service that simulates Closira's core customer enquiry-handling workflow. Built with Python + FastAPI.

---

## Setup and Run

### Prerequisites

- Python 3.10+
- pip

### Installation

```bash
git clone <repo-url>
cd closira-backend

pip install -r requirements.txt
```

### Run the Server

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.
Interactive docs (Swagger UI): `http://localhost:8000/docs`
ReDoc: `http://localhost:8000/redoc`

### Run Tests

```bash
pytest tests/ -v
```

All 18 tests should pass. The test suite uses a separate SQLite file (`test_closira.db`) that is created and torn down per test run.

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/enquiry` | Create a new inbound enquiry. Returns a job ID immediately. |
| `POST` | `/enquiry/{id}/followup` | Schedule a follow-up with a delay and optional message template. |
| `POST` | `/enquiry/{id}/escalate` | Manually escalate an enquiry to a human agent. |
| `GET` | `/enquiry/{id}/history` | Full conversation history and status timeline. |
| `GET` | `/health` | API status + database connectivity. |

See `api_tests.http` for example payloads (usable with VS Code REST Client or any `.http`-compatible tool).

---

## Database: SQLite

**Choice rationale:** SQLite was chosen over PostgreSQL for this prototype because:

1. **Zero setup friction** — no Docker, no credentials, no service to start. A new engineer can clone and run in under a minute.
2. **Suitable for the scope** — this is a single-process prototype with no concurrent write contention that would expose SQLite's limitations.
3. **Same ORM, same schema** — the SQLAlchemy models are database-agnostic. Switching to PostgreSQL requires changing exactly one line: the `DATABASE_URL` in `app/core/database.py`.

**Known limitation:** SQLite does not handle high concurrent writes well. For production, swap `DATABASE_URL` to a PostgreSQL connection string and remove the `check_same_thread` argument.

---

## Async Processing: FastAPI BackgroundTasks vs Celery

**Choice: FastAPI BackgroundTasks**

| | FastAPI BackgroundTasks | Celery |
|---|---|---|
| Setup | Zero — built into FastAPI | Requires Redis/RabbitMQ broker + worker process |
| Deployment | Single process | Multi-process (API + worker + broker) |
| Persistence | Task lost if process dies | Tasks survive restarts via broker queue |
| Monitoring | Logs only | Full task status, retries, dashboards |
| Suitable for | Low-volume, non-critical background work | High-volume, mission-critical async jobs |

**Why BackgroundTasks here:** The SOP matching task is fast (pure keyword matching, no I/O), non-critical (if lost, the enquiry still exists — it just won't have a matched SOP yet), and the prototype runs as a single process. BackgroundTasks keeps the setup completely self-contained.

**When to switch to Celery:** If Closira needs guaranteed task delivery, retries on failure, distributed workers, or task prioritisation — Celery with Redis is the right move. The task logic in `app/services/tasks.py` is already isolated and would require no structural change to migrate.

---

## Database Schema

### `enquiries`

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT (UUID) | Primary key |
| `channel` | TEXT | `whatsapp` / `email` / `call` |
| `customer_name` | TEXT | Name provided at creation |
| `message` | TEXT | Original inbound message |
| `status` | TEXT | `open` / `escalated` / `closed` |
| `sop_matched` | TEXT (nullable) | Name of matched SOP, if any |
| `suggested_response` | TEXT (nullable) | AI-suggested reply for the matched SOP |
| `created_at` | DATETIME | Creation timestamp |
| `updated_at` | DATETIME | Last update timestamp |

### `enquiry_events`

Append-only event log. Forms the status timeline shown in `/history`.

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT (UUID) | Primary key |
| `enquiry_id` | TEXT (FK) | References `enquiries.id` |
| `event_type` | TEXT | `created` / `sop_matched` / `escalated` / `followup_scheduled` / `task_processed` |
| `detail` | TEXT | Human-readable description of the event |
| `created_at` | DATETIME | Event timestamp |

### `followups`

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT (UUID) | Primary key |
| `enquiry_id` | TEXT (FK) | References `enquiries.id` |
| `delay_minutes` | INTEGER | Delay before follow-up executes |
| `message_template` | TEXT (nullable) | Optional message template |
| `scheduled_at` | DATETIME | Computed: `created_at + delay` |
| `created_at` | DATETIME | When the follow-up was scheduled |

---

## SOP Matching Logic

Five hardcoded SOPs are matched using keyword scoring in `app/services/sop.py`:

| SOP Name | Trigger Keywords (sample) |
|----------|--------------------------|
| `booking_enquiry` | book, appointment, schedule, slot, reserve |
| `pricing_question` | price, pricing, cost, quote, rate, plan, fee |
| `complaint` | complaint, unhappy, frustrated, refund, angry, unacceptable |
| `after_hours_message` | after hours, closed, timing, working hours, office hours |
| `general_support` | help, support, issue, problem, error, question |

**How it works:** Each message is lowercased and scored against each SOP's keyword list. The SOP with the highest keyword hit count (minimum 1) is selected. If no SOP scores above the threshold, the enquiry is automatically escalated and flagged in the event log.

---

## Structured Logging

All key events emit JSON-structured logs to stdout:

```json
{"asctime": "2026-05-23T09:00:00", "name": "closira.task", "levelname": "INFO", "message": "sop_matched", "enquiry_id": "abc-123", "sop": "pricing_question"}
```

Key log events:
- `enquiry_created` — new enquiry received
- `sop_matched` — SOP identified for the message
- `auto_escalation_triggered` — no SOP match, enquiry escalated
- `escalation_triggered` — manual escalation via API
- `followup_scheduled` — follow-up recorded
- `task_completed` — background task finished

---

## Project Structure

```
closira-backend/
├── app/
│   ├── main.py                  # FastAPI app entrypoint
│   ├── core/
│   │   ├── database.py          # SQLAlchemy engine + session
│   │   └── logging.py           # JSON structured logger
│   ├── models/
│   │   └── enquiry.py           # ORM models (Enquiry, EnquiryEvent, FollowUp)
│   ├── schemas/
│   │   └── enquiry.py           # Pydantic request/response schemas
│   ├── routers/
│   │   ├── enquiry.py           # All /enquiry endpoints
│   │   └── health.py            # GET /health
│   └── services/
│       ├── sop.py               # SOP keyword matching logic
│       └── tasks.py             # Background task: process_enquiry_task
├── tests/
│   └── test_api.py              # 18 tests covering all endpoints + edge cases
├── api_tests.http               # HTTP test file (VS Code REST Client)
├── requirements.txt
└── README.md
```

---

## Trade-offs and Known Limitations

1. **No authentication / multi-tenancy** — There is no API key, JWT, or tenant isolation. The schema has no `tenant_id` column. In production, every enquiry and event row should include a `tenant_id`, and all queries should be scoped to it. I've left this as a stub-ready gap rather than adding fake auth that would obscure the core logic.

2. **Follow-ups are not actually sent** — The `followups` table records scheduled follow-ups with a `scheduled_at` timestamp, but there is no scheduler (Celery Beat, APScheduler) that actually dispatches them at that time. In production, a periodic task would scan for due follow-ups and send them via the appropriate channel adapter.

3. **No channel adapters** — WhatsApp, email, and call are accepted as enum values, but there is no integration with Twilio, SendGrid, or any telephony provider. These would be plugged in at the delivery layer.

4. **SQLite for dev only** — See the database section above. One-line swap to PostgreSQL for production.

5. **SOP matching is keyword-only** — No embeddings, no semantic similarity. Sufficient for the prototype; a production system would use a vector similarity approach or a fine-tuned classifier.
