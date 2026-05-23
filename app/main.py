from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.database import engine, Base
from app.routers import enquiry, health

# Create all tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Closira Enquiry API",
    description=(
        "Backend service powering Closira's inbound customer enquiry pipeline. "
        "Handles enquiry creation, async SOP matching, follow-up scheduling, "
        "human escalation, and full conversation history."
    ),
    version="1.0.0",
    contact={
        "name": "Closira Engineering",
        "email": "engineering@closira.com",
    },
    license_info={
        "name": "Private",
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(enquiry.router)
app.include_router(health.router)


@app.get("/", include_in_schema=False)
def root():
    return {"message": "Closira Enquiry API is running. Visit /docs for the full API reference."}
