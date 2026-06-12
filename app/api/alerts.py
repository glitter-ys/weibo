from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AlertLog

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


class AlertOut(BaseModel):
    id: int
    rule_name: str
    rule_type: str
    price_cny: float
    message: str
    status: str
    error: str | None
    sent_at: datetime


@router.get("", response_model=list[AlertOut])
def list_alerts(limit: int = Query(50, ge=1, le=500)) -> list[AlertOut]:
    with SessionLocal() as s:
        rows = s.execute(
            select(AlertLog).order_by(AlertLog.sent_at.desc()).limit(limit)
        ).scalars().all()
    return [
        AlertOut(
            id=r.id,
            rule_name=r.rule_name,
            rule_type=r.rule_type,
            price_cny=r.price_cny,
            message=r.message,
            status=r.status,
            error=r.error,
            sent_at=r.sent_at,
        )
        for r in rows
    ]
