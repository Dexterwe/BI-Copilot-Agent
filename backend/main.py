from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import resume_agent_stream, run_agent_stream
from db import SCHEMA_CATALOG, init_database

load_dotenv()
init_database()

app = FastAPI(title="BI Copilot Agent API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LLMConfig(BaseModel):
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1)
    history: List[Dict[str, str]] = Field(default_factory=list)
    drill_filter: Optional[Dict[str, str]] = None
    llm_config: Optional[LLMConfig] = None


class ResumeRequest(BaseModel):
    run_id: str
    decision: str = Field(..., pattern="^(approve|approve_safe|reject)$")
    edited_sql: Optional[str] = None


@app.get("/api/health")
def health() -> Dict[str, Any]:
    has_env_key = bool((os.getenv("LLM_API_KEY") or "").strip())
    force_mock = os.getenv("FORCE_MOCK_MODE", "false").lower() == "true"
    return {
        "status": "ok",
        "table_count": len(SCHEMA_CATALOG),
        "default_mode": "mock" if (force_mock or not has_env_key) else "llm",
        "default_model": os.getenv("LLM_MODEL", "deepseek-chat"),
    }


@app.get("/api/schema")
def list_schema() -> Dict[str, Any]:
    return {
        "tables": [
            {
                "table": t["table"],
                "domain": t["domain"],
                "description": t["description"],
                "columns": [{"name": c[0], "type": c[1], "desc": c[2]} for c in t["columns"]],
            }
            for t in SCHEMA_CATALOG
        ]
    }


@app.post("/api/chat")
async def chat_stream(req: ChatRequest) -> StreamingResponse:
    cfg = req.llm_config or LLMConfig()
    return StreamingResponse(
        run_agent_stream(
            query=req.query,
            history=req.history,
            drill_filter=req.drill_filter,
            api_key=cfg.api_key,
            base_url=cfg.base_url,
            model=cfg.model,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/chat/resume")
async def chat_resume(req: ResumeRequest) -> StreamingResponse:
    return StreamingResponse(
        resume_agent_stream(
            run_id=req.run_id,
            decision=req.decision,
            edited_sql=req.edited_sql,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
