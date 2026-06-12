from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Rule

router = APIRouter(prefix="/api/rules", tags=["rules"])

RuleType = Literal["threshold", "change_rate", "cost_based", "daily_report"]


class RuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    type: RuleType
    enabled: bool = True
    cooldown_sec: int = Field(default=1800, ge=0)
    params: dict[str, Any] = Field(default_factory=dict)


class RulePatch(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    cooldown_sec: int | None = None
    params: dict[str, Any] | None = None


class RuleOut(BaseModel):
    id: int
    name: str
    type: str
    enabled: bool
    cooldown_sec: int
    params: dict[str, Any]
    last_fired_at: datetime | None
    created_at: datetime


def _to_out(row: Rule) -> RuleOut:
    return RuleOut(
        id=row.id,
        name=row.name,
        type=row.type,
        enabled=row.enabled,
        cooldown_sec=row.cooldown_sec,
        params=json.loads(row.params_json or "{}"),
        last_fired_at=row.last_fired_at,
        created_at=row.created_at,
    )


def _validate_params(rule_type: str, params: dict[str, Any]) -> None:
    if rule_type == "threshold":
        if params.get("above") is None and params.get("below") is None:
            raise HTTPException(422, "threshold 规则必须提供 above 或 below")
    elif rule_type == "change_rate":
        if not params.get("window_min") or not params.get("threshold_pct"):
            raise HTTPException(422, "change_rate 规则必须提供 window_min 和 threshold_pct")
        if params.get("direction", "both") not in ("both", "up", "down"):
            raise HTTPException(422, "direction 必须是 both/up/down")
    elif rule_type == "cost_based":
        if params.get("take_profit_pct") is None and params.get("stop_loss_pct") is None:
            raise HTTPException(422, "cost_based 规则必须提供 take_profit_pct 或 stop_loss_pct")
    elif rule_type == "daily_report":
        if not params.get("cron"):
            raise HTTPException(422, "daily_report 规则必须提供 cron")


@router.get("", response_model=list[RuleOut])
def list_rules() -> list[RuleOut]:
    with SessionLocal() as s:
        rows = s.execute(select(Rule).order_by(Rule.created_at.desc())).scalars().all()
    return [_to_out(r) for r in rows]


@router.post("", response_model=RuleOut)
def create_rule(payload: RuleIn) -> RuleOut:
    _validate_params(payload.type, payload.params)
    with SessionLocal() as s:
        row = Rule(
            name=payload.name,
            type=payload.type,
            enabled=payload.enabled,
            cooldown_sec=payload.cooldown_sec,
            params_json=json.dumps(payload.params, ensure_ascii=False),
        )
        s.add(row)
        s.commit()
        s.refresh(row)
        return _to_out(row)


@router.patch("/{rule_id}", response_model=RuleOut)
def patch_rule(rule_id: int, payload: RulePatch) -> RuleOut:
    with SessionLocal() as s:
        row: Rule | None = s.get(Rule, rule_id)
        if not row:
            raise HTTPException(404, "规则不存在")
        if payload.name is not None:
            row.name = payload.name
        if payload.enabled is not None:
            row.enabled = payload.enabled
        if payload.cooldown_sec is not None:
            row.cooldown_sec = payload.cooldown_sec
        if payload.params is not None:
            _validate_params(row.type, payload.params)
            row.params_json = json.dumps(payload.params, ensure_ascii=False)
        s.commit()
        s.refresh(row)
        return _to_out(row)


@router.delete("/{rule_id}")
def delete_rule(rule_id: int) -> dict[str, bool]:
    with SessionLocal() as s:
        row: Rule | None = s.get(Rule, rule_id)
        if not row:
            raise HTTPException(404, "规则不存在")
        s.delete(row)
        s.commit()
    return {"ok": True}
