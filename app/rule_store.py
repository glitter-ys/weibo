"""规则和持仓的 DB 读写。

Phase 2 起，规则和持仓都从 DB 读，可由网页面板增删。YAML 里若仍有 positions，
首次启动时一次性导入到 DB（之后 YAML 内容不再被读取）。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import AppConfig
from app.db import SessionLocal
from app.models import Position, Rule
from app.rules.base import PositionView, TickRule
from app.rules.change_rate import ChangeRateRule
from app.rules.cost_based import CostBasedRule
from app.rules.daily_report import DailyReportRule
from app.rules.threshold import ThresholdRule

logger = logging.getLogger(__name__)


def _build_tick_rule(row: Rule) -> TickRule | None:
    params = json.loads(row.params_json or "{}")
    rule: TickRule
    if row.type == "threshold":
        rule = ThresholdRule(
            name=row.name,
            enabled=row.enabled,
            cooldown_sec=row.cooldown_sec,
            above=params.get("above"),
            below=params.get("below"),
        )
    elif row.type == "change_rate":
        rule = ChangeRateRule(
            name=row.name,
            enabled=row.enabled,
            cooldown_sec=row.cooldown_sec,
            window_min=int(params["window_min"]),
            threshold_pct=float(params["threshold_pct"]),
            direction=params.get("direction", "both"),
        )
    elif row.type == "cost_based":
        rule = CostBasedRule(
            name=row.name,
            enabled=row.enabled,
            cooldown_sec=row.cooldown_sec,
            take_profit_pct=params.get("take_profit_pct"),
            stop_loss_pct=params.get("stop_loss_pct"),
        )
    else:
        return None  # daily_report 不在 tick 评估
    rule.last_fired_at = row.last_fired_at
    rule.db_id = row.id  # type: ignore[attr-defined]
    return rule


def load_tick_rules() -> list[TickRule]:
    out: list[TickRule] = []
    with SessionLocal() as s:
        rows = s.execute(
            select(Rule).where(Rule.enabled.is_(True), Rule.type != "daily_report")
        ).scalars().all()
    for row in rows:
        try:
            r = _build_tick_rule(row)
            if r:
                out.append(r)
        except Exception as e:  # noqa: BLE001
            logger.exception("规则 #%d %r 装载失败：%s", row.id, row.name, e)
    return out


def load_daily_rules() -> list[DailyReportRule]:
    with SessionLocal() as s:
        rows = s.execute(
            select(Rule).where(Rule.enabled.is_(True), Rule.type == "daily_report")
        ).scalars().all()
    out: list[DailyReportRule] = []
    for row in rows:
        params = json.loads(row.params_json or "{}")
        cron = params.get("cron")
        if not cron:
            logger.warning("daily_report 规则 #%d %r 缺少 cron，跳过", row.id, row.name)
            continue
        rule = DailyReportRule(name=row.name, cron=cron, enabled=row.enabled)
        rule.db_id = row.id  # type: ignore[attr-defined]
        out.append(rule)
    return out


def mark_rule_fired(rule_id: int, ts: datetime) -> None:
    with SessionLocal() as s:
        s.execute(update(Rule).where(Rule.id == rule_id).values(last_fired_at=ts))
        s.commit()


def load_positions() -> list[PositionView]:
    with SessionLocal() as s:
        rows = s.execute(select(Position)).scalars().all()
    return [PositionView(buy_price=r.buy_price, weight_gram=r.weight_gram) for r in rows]


def bootstrap_from_yaml(cfg: AppConfig) -> None:
    """首次启动：YAML 里的 positions 和 rules 在 DB 为空时一次性导入。"""
    with SessionLocal() as s:
        _bootstrap_positions(s, cfg)
        _bootstrap_rules(s, cfg)
        s.commit()


def _bootstrap_positions(s: Session, cfg: AppConfig) -> None:
    if not cfg.positions:
        return
    existing = s.execute(select(Position).limit(1)).scalar_one_or_none()
    if existing is not None:
        return
    for p in cfg.positions:
        s.add(
            Position(
                buy_price=p.buy_price,
                weight_gram=p.weight_gram,
                buy_time=p.buy_time,
                note=p.note,
            )
        )
    logger.info("从 YAML 导入 %d 条持仓到 DB", len(cfg.positions))


def _bootstrap_rules(s: Session, cfg: AppConfig) -> None:
    if not cfg.rules:
        return
    existing = s.execute(select(Rule).limit(1)).scalar_one_or_none()
    if existing is not None:
        return
    for r in cfg.rules:
        params: dict = {}
        if r.type == "threshold":
            if r.above is not None:
                params["above"] = r.above
            if r.below is not None:
                params["below"] = r.below
        elif r.type == "daily_report":
            params["cron"] = r.cron
        s.add(
            Rule(
                name=r.name,
                type=r.type,
                enabled=r.enabled,
                cooldown_sec=cfg.notifier.cooldown_sec(),
                params_json=json.dumps(params, ensure_ascii=False),
            )
        )
    logger.info("从 YAML 导入 %d 条规则到 DB", len(cfg.rules))
