# Closira Enquiry API

A lightweight backend service that simulates Closira's core customer enquiry-handling workflow. Built with Python + FastAPI.

---

## Setup and Run

### Prerequisites

- Python 3.10 or higher
- pip (comes bundled with Python)

### Installation

```bash
git clone <repo-url>
cd closira-backend

pip install -r requirements.txt
```

> **Note:** If you get a permissions error, try `pip install -r requirements.txt --user`

### Run the Server

```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.

- **Swagger UI (interactive docs):** `http://localhost:8000/docs` — you can test every endpoint directly from the browser here
- **ReDoc:** `http://localhost:8000/redoc`

The database file (`closira.db`) is created automatically in the project root on first run. No setup required.

### Run Tests

```bash
pytest tests/ -v
```

All 18 tests should pass. The test suite creates its own separate database file (`test_closira.db`) so it never touches your development data. This file is also created automatically — nothing to configure.

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/enquiry` | Create a new inbound enquiry. Returns an `enquiry_id` immediately without blocking. |
| `POST` | `/enquiry/{id}/followup` | Schedule a follow-up with a delay (in minutes) and an optional message template. |
| `POST` | `/enquiry/{id}/escalate` | Manually escalate an enquiry to a human agent with a reason. |
| `GET` | `/enquiry/{id}/history` | Full conversation history and status timeline for a given enquiry. |
| `GET` | `/health` | Confirms the API is running and the database is reachable. |

> **Tip:** The `{id}` in the URLs above is the `enquiry_id` returned when you create an enquiry via `POST /enquiry`.

See `api_tests.http` for ready-to-run example requests (open in VS Code with the REST Client extension installed).

---

## How It Works (Quick Overview)

1. A customer sends a message via WhatsApp, email, or call.
2. You call `POST /enquiry` with the channel, customer name, and message.
3. The API returns an `enquiry_id` immediately — it does not wait.
4. In the background, the system checks the message against 5 predefined SOPs (Standard Operating Procedures) using keyword matching.
   - If a match is found, the enquiry is updated with the matched SOP and a suggested response.
   - If no match is found, the enquiry is automatically escalated for a human agent to handle.
5. You can then schedule follow-ups, manually escalate, or fetch the full history at any time.

---

## Database: SQLite

**Choice rationale:** SQLite was chosen over PostgreSQL for this prototype because:

1. **Zero setup** — no Docker, no credentials, no separate service to start. Clone the repo, install requirements, and run. That's it.
2. **Right size for the scope** — this is a single-process prototype. SQLite handles it perfectly.
3. **Easy to swap later** — the SQLAlchemy ORM layer is database-agnostic. Switching to PostgreSQL in production means changing exactly one line in `app/core/database.py`:
   ```python
   # Change this:
   DATABASE_URL = "sqlite:///./closira.db"
   # To this:
   DATABASE_URL = "postgresql://user:password@localhost/closira"
   ```

**Known limitation:** SQLite does not handle many simultaneous writes well. For a production system with multiple workers, use PostgreSQL.

---

## Async Processing: FastAPI BackgroundTasks vs Celery

**Choice: FastAPI BackgroundTasks**

| | FastAPI BackgroundTasks | Celery |
|---|---|---|
| Setup | Zero — built into FastAPI | Requires Redis/RabbitMQ broker + a separate worker process |
| Deployment | Single process | Multiple processes (API + worker + broker) |
| Task persistence | Task is lost if the process crashes | Tasks survive restarts via the broker queue |
| Monitoring | Logs only | Full task status, retries, dashboards (Flower) |
| Best for | Low-volume, fast, non-critical background work | High-volume or mission-critical async jobs |

**Why BackgroundTasks here:** The SOP matching task is fast (pure keyword matching, no network or disk I/O) and non-critical — if the process crashes after an enquiry is created, the enquiry record still exists, it just won't have a matched SOP yet. BackgroundTasks keeps the entire project self-contained with no external dependencies.

**When to switch to Celery:** If Closira needs guaranteed delivery (tasks must not be lost), automatic retries on failure, or the ability to scale workers independently — Celery with Redis is the right move. The task logic in `app/services/tasks.py` is already isolated in its own function, so migrating would require no structural change to the rest of the codebase.

---

## Database Schema

### `enquiries`

The main table. One row per inbound customer enquiry.

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT (UUID) | Primary key. This is the `enquiry_id` used in all API calls. |
| `channel` | TEXT | `whatsapp` / `email` / `call` |
| `customer_name` | TEXT | Name provided at creation |
| `message` | TEXT | Original inbound message |
| `status` | TEXT | `open` / `escalated` / `closed` |
| `sop_matched` | TEXT (nullable) | Name of matched SOP, populated by the background task |
| `suggested_response` | TEXT (nullable) | Suggested reply for the matched SOP |
| `created_at` | DATETIME | When the enquiry was created |
| `updated_at` | DATETIME | When the enquiry was last modified |

### `enquiry_events`

An append-only log of everything that happens to an enquiry. This forms the status timeline returned by `GET /enquiry/{id}/history`.

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT (UUID) | Primary key |
| `enquiry_id` | TEXT (FK) | References `enquiries.id` |
| `event_type` | TEXT | `created` / `sop_matched` / `escalated` / `followup_scheduled` / `task_processed` |
| `detail` | TEXT | Human-readable description of what happened |
| `created_at` | DATETIME | When this event occurred |

### `followups`

Stores scheduled follow-ups for open enquiries.

| Column | Type | Description |
|--------|------|-------------|
| `id` | TEXT (UUID) | Primary key |
| `enquiry_id` | TEXT (FK) | References `enquiries.id` |
| `delay_minutes` | INTEGER | How many minutes after scheduling the follow-up should be sent |
| `message_template` | TEXT (nullable) | Optional message template (e.g. `"Hi {name}, following up!"`) |
| `scheduled_at` | DATETIME | Exact datetime when the follow-up is due (`now + delay_minutes`) |
| `created_at` | DATETIME | When the follow-up was scheduled |

---

## SOP Matching Logic

Five hardcoded SOPs are defined in `app/services/sop.py`. The background task scores the inbound message against each one using keyword matching, and picks the highest-scoring SOP.

| SOP Name | Trigger Keywords (sample) |
|----------|--------------------------|
| `booking_enquiry` | book, appointment, schedule, slot, reserve |
| `pricing_question` | price, pricing, cost, quote, rate, plan, fee |
| `complaint` | complaint, unhappy, frustrated, refund, angry, unacceptable |
| `after_hours_message` | after hours, closed, timing, working hours, office hours |
| `general_support` | help, support, issue, problem, error, question |

If no SOP scores at least 1 keyword match, the enquiry is automatically marked as `escalated` and an event is logged.

---

## Structured Logging

All key events emit JSON-formatted logs to stdout, making them easy to parse with any log aggregation tool (Datadog, CloudWatch, etc.):

```json
{"asctime": "2026-05-23T09:00:00", "name": "closira.task", "levelname": "INFO", "message": "sop_matched", "enquiry_id": "abc-123", "sop": "pricing_question"}
```

Key log events:

| Event | When it fires |
|---|---|
| `enquiry_created` | New enquiry received via `POST /enquiry` |
| `sop_matched` | Background task found a matching SOP |
| `auto_escalation_triggered` | No SOP match — enquiry auto-escalated |
| `escalation_triggered` | Manual escalation via `POST /enquiry/{id}/escalate` |
| `followup_scheduled` | Follow-up recorded via `POST /enquiry/{id}/followup` |
| `task_completed` | Background task finished processing |

---

## Project Structure

```
closira-backend/
├── app/
│   ├── main.py                  # FastAPI app entry point — registers routers, creates DB tables
│   ├── core/
│   │   ├── database.py          # Database connection and session management
│   │   └── logging.py           # JSON structured logger setup
│   ├── models/
│   │   └── enquiry.py           # Database table definitions (Enquiry, EnquiryEvent, FollowUp)
│   ├── schemas/
│   │   └── enquiry.py           # Request and response data shapes (Pydantic)
│   ├── routers/
│   │   ├── enquiry.py           # All /enquiry endpoints
│   │   └── health.py            # GET /health
│   └── services/
│       ├── sop.py               # SOP keyword matching logic
│       └── tasks.py             # Background task: runs after every new enquiry
├── tests/
│   └── test_api.py              # 18 tests covering all endpoints and edge cases
├── api_tests.http               # Ready-to-run HTTP requests (VS Code REST Client)
├── requirements.txt
└── README.md
```

---

## Trade-offs and Known Limitations

1. **No authentication or multi-tenancy** — There is no API key, JWT, or tenant isolation. In production, every table should have a `tenant_id` column and all queries should be scoped to it. Left as a stub-ready gap here to avoid obscuring the core logic with fake auth.

2. **Follow-ups are recorded but not dispatched** — The `followups` table stores the scheduled time, but nothing actually sends a message at that time. A production system would add a scheduler (Celery Beat or APScheduler) that polls for due follow-ups and delivers them via the appropriate channel.

3. **No channel adapters** — WhatsApp, email, and call are accepted as input values, but there is no integration with Twilio, SendGrid, or any telephony provider. These would plug in at the delivery layer.

4. **SQLite for development only** — See the database section. One-line change to switch to PostgreSQL.

5. **Keyword-only SOP matching** — No semantic understanding. A production system would use vector embeddings or a fine-tuned classifier for more accurate matching.