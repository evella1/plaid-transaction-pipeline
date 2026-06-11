# app/main.py
from fastapi import FastAPI

from app.api import auth

app = FastAPI(
    title="Plaid Transaction Pipeline",
    description=(
        "Multi-tenant financial data pipeline: ingests Plaid webhooks, "
        "processes transactions asynchronously, and applies a "
        "tenant-configurable rules engine."
    ),
    version="0.1.0",
)

app.include_router(auth.router)


@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok"}
