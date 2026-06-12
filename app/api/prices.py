from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.db import SessionLocal
from app.models import PriceTick

router = APIRouter(prefix="/api", tags=["prices"])

RANGE_TO_DELTA: dict[str, timedelta] = {
    "1d": timedelta(days=1),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}


class TickPoint(BaseModel):
    ts: datetime
    price: float


class PricesOut(BaseModel):
    points: list[TickPoint]
    range: str


@router.get("/prices", response_model=PricesOut)
def get_prices(
    range: Literal["1d", "7d", "30d"] = Query("1d"),
) -> PricesOut:
    cutoff = datetime.now() - RANGE_TO_DELTA[range]
    with SessionLocal() as s:
        rows = s.execute(
            select(PriceTick).where(PriceTick.ts >= cutoff).order_by(PriceTick.ts.asc())
        ).scalars().all()

    # 7d/30d 数据量大，做简单下采样到 ~500 个点
    target = 500
    if len(rows) > target * 1.5:
        step = max(1, len(rows) // target)
        rows = rows[::step]

    return PricesOut(
        points=[TickPoint(ts=r.ts, price=r.price_cny) for r in rows],
        range=range,
    )
