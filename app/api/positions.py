from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Position

router = APIRouter(prefix="/api/positions", tags=["positions"])


class PositionIn(BaseModel):
    buy_price: float = Field(gt=0)
    weight_gram: float = Field(gt=0)
    buy_time: date | None = None
    note: str = ""


class PositionOut(BaseModel):
    id: int
    buy_price: float
    weight_gram: float
    buy_time: date
    note: str
    created_at: datetime


def _to_out(row: Position) -> PositionOut:
    return PositionOut(
        id=row.id,
        buy_price=row.buy_price,
        weight_gram=row.weight_gram,
        buy_time=row.buy_time,
        note=row.note,
        created_at=row.created_at,
    )


@router.get("", response_model=list[PositionOut])
def list_positions() -> list[PositionOut]:
    with SessionLocal() as s:
        rows = s.execute(select(Position).order_by(Position.buy_time.desc())).scalars().all()
    return [_to_out(r) for r in rows]


@router.post("", response_model=PositionOut)
def create_position(payload: PositionIn) -> PositionOut:
    with SessionLocal() as s:
        row = Position(
            buy_price=payload.buy_price,
            weight_gram=payload.weight_gram,
            buy_time=payload.buy_time or date.today(),
            note=payload.note,
        )
        s.add(row)
        s.commit()
        s.refresh(row)
        return _to_out(row)


@router.delete("/{position_id}")
def delete_position(position_id: int) -> dict[str, bool]:
    with SessionLocal() as s:
        row: Position | None = s.get(Position, position_id)
        if not row:
            raise HTTPException(404, "持仓不存在")
        s.delete(row)
        s.commit()
    return {"ok": True}
