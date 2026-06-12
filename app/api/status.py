from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.db import SessionLocal
from app.models import PriceTick

router = APIRouter(prefix="/api", tags=["status"])


class TickOut(BaseModel):
    price: float
    ts: datetime
    source: str


class StatusOut(BaseModel):
    last_tick: TickOut | None
    fetcher_primary: str
    fetcher_fallback: str | None
    notifier: str
    scheduler_running: bool


@router.get("/status", response_model=StatusOut)
def get_status(request: Request) -> StatusOut:
    cfg = request.app.state.cfg
    sched = request.app.state.sched
    with SessionLocal() as s:
        row: PriceTick | None = s.execute(
            select(PriceTick).order_by(PriceTick.ts.desc()).limit(1)
        ).scalar_one_or_none()
    return StatusOut(
        last_tick=TickOut(price=row.price_cny, ts=row.ts, source=row.source) if row else None,
        fetcher_primary=cfg.fetch.primary,
        fetcher_fallback=cfg.fetch.fallback,
        notifier=request.app.state.notifier_name,
        scheduler_running=sched.running,
    )
