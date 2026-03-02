from __future__ import annotations

from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import pipeline as pipeline_router
from src.api.routes import newsletter as newsletter_router

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

def create_app() -> FastAPI:
    app = FastAPI(
        title="AI Synapse Newsletter Agent",
        description=(
            "Automation agent for the Apexon AI Synapse newsletter. "
            "Ingests Viva Engage community posts, scores them, scrubs sensitive content, "
            "synthesizes insights with LLM, and assembles a publishable newsletter."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",    
            "http://localhost:5173",    
            "http://localhost:8080",    
            "http://127.0.0.1:3000",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(pipeline_router.router,    prefix="/api")
    app.include_router(newsletter_router.router,  prefix="/api")
    @app.get("/api/health", tags=["System"])
    def health():
        return {"status": "ok", "service": "AI Synapse Newsletter Agent"}

    @app.get("/api/status", tags=["System"])
    def agent_status():
        from src.newsletter.state import NewsletterStateManager
        from src.config import get_llm_config
        sm      = NewsletterStateManager()
        drafts  = sm.list_all()
        cfg     = get_llm_config()
        return {
            "total_issues":    len(drafts),
            "pending":         sum(1 for d in drafts if d.status == "pending"),
            "in_review":       sum(1 for d in drafts if d.status == "review"),
            "approved":        sum(1 for d in drafts if d.status == "approved"),
            "sent":            sum(1 for d in drafts if d.status == "sent"),
            "rejected":        sum(1 for d in drafts if d.status == "rejected"),
            "llm_provider":    cfg.get("llm", {}).get("provider", "unknown"),
        }

    return app


app = create_app()
