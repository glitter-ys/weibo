from __future__ import annotations

import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app import rule_store
from app.config import AppConfig
from app.db import SessionLocal
from app.fetcher import Fetcher
from app.fetcher.base import PriceQuote
from app.market_hours import is_trading_now
from app.models import AlertLog, PriceTick
from app.notifier.base import Notifier
from app.rules.base import Alert, EvalContext
from app.rules.daily_report import DailyReportRule

logger = logging.getLogger(__name__)

DAILY_JOB_PREFIX = "daily_report::"


def _persist_tick(quote: PriceQuote) -> PriceTick:
    with SessionLocal() as s:
        tick = PriceTick(source=quote.source, price_cny=quote.price_cny, ts=quote.ts)
        s.add(tick)
        s.commit()
        s.refresh(tick)
        return tick


def _prev_quote(before_ts: datetime) -> PriceQuote | None:
    with SessionLocal() as s:
        row: PriceTick | None = s.execute(
            select(PriceTick).where(PriceTick.ts < before_ts).order_by(PriceTick.ts.desc()).limit(1)
        ).scalar_one_or_none()
        if not row:
            return None
        return PriceQuote(source=row.source, price_cny=row.price_cny, ts=row.ts)


def _log_alert(alert: Alert, status: str, error: str | None = None) -> None:
    with SessionLocal() as s:
        s.add(
            AlertLog(
                rule_name=alert.rule_name,
                rule_type=alert.rule_type,
                price_cny=alert.price_cny,
                message=alert.message,
                status=status,
                error=error,
            )
        )
        s.commit()


def _send(notifier: Notifier, alert: Alert) -> None:
    try:
        notifier.send(alert.message)
        _log_alert(alert, status="sent")
    except Exception as e:  # noqa: BLE001
        logger.exception("推送失败：%s", e)
        _log_alert(alert, status="failed", error=str(e))


def build_fetch_job(
    cfg: AppConfig,
    primary: Fetcher,
    fallback: Fetcher | None,
    notifier: Notifier,
):
    last_attempted: dict[str, datetime] = {}

    def job() -> None:
        now = datetime.now()
        trading = is_trading_now(now, skip_holidays=cfg.fetch.skip_holidays)
        if not trading:
            last = last_attempted.get("ts")
            if last and (now - last).total_seconds() < cfg.fetch.interval_off_sec:
                return
        last_attempted["ts"] = now

        quote: PriceQuote | None = None
        for source in (primary, fallback) if fallback else (primary,):
            if source is None:
                continue
            try:
                quote = source.fetch()
                break
            except Exception as e:  # noqa: BLE001
                logger.warning("数据源 %s 失败：%s", source.name, e)
        if quote is None:
            logger.error("所有数据源都失败，跳过本次")
            return

        prev = _prev_quote(before_ts=quote.ts)
        _persist_tick(quote)
        logger.info("tick source=%s price=%.2f trading=%s", quote.source, quote.price_cny, trading)

        # 每次 tick 重新从 DB 加载规则和持仓（让 web 面板上的修改即时生效）
        tick_rules = rule_store.load_tick_rules()
        positions = rule_store.load_positions()
        ctx = EvalContext(quote=quote, prev_quote=prev, positions=positions)

        for rule in tick_rules:
            if rule.in_cooldown(now):
                continue
            try:
                alert = rule.evaluate(ctx)
            except Exception as e:  # noqa: BLE001
                logger.exception("规则 %s 评估失败：%s", rule.name, e)
                continue
            if alert is None:
                continue
            logger.info("规则命中：%s", rule.name)
            rule.mark_fired(now)
            db_id = getattr(rule, "db_id", None)
            if db_id is not None:
                rule_store.mark_rule_fired(db_id, now)
            _send(notifier, alert)

    return job


def build_daily_job(rule: DailyReportRule, notifier: Notifier):
    def job() -> None:
        positions = rule_store.load_positions()
        alert = rule.compose(positions)
        if alert is None:
            logger.warning("daily_report %s 跳过：暂无价格数据", rule.name)
            return
        _send(notifier, alert)

    return job


def _sync_daily_jobs(sched: BackgroundScheduler, notifier: Notifier) -> None:
    """从 DB 同步 daily_report cron 任务（增/删/改）。"""
    desired = {f"{DAILY_JOB_PREFIX}{r.db_id}": r for r in rule_store.load_daily_rules()}  # type: ignore[attr-defined]
    existing_ids = {
        j.id for j in sched.get_jobs() if j.id and j.id.startswith(DAILY_JOB_PREFIX)
    }
    for jid in existing_ids - desired.keys():
        sched.remove_job(jid)
        logger.info("移除 daily_report job %s", jid)
    for jid, rule in desired.items():
        try:
            trigger = CronTrigger.from_crontab(rule.cron, timezone="Asia/Shanghai")
        except Exception as e:  # noqa: BLE001
            logger.exception("daily_report %r cron %r 解析失败：%s", rule.name, rule.cron, e)
            continue
        sched.add_job(
            build_daily_job(rule, notifier),
            trigger=trigger,
            id=jid,
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )


def build_scheduler(
    cfg: AppConfig,
    primary: Fetcher,
    fallback: Fetcher | None,
    notifier: Notifier,
) -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone="Asia/Shanghai")
    sched.add_job(
        build_fetch_job(cfg, primary, fallback, notifier),
        trigger="interval",
        seconds=cfg.fetch.interval_trading_sec,
        next_run_time=datetime.now() + timedelta(seconds=2),
        id="fetch_tick",
        max_instances=1,
        coalesce=True,
    )
    # 每分钟同步一次 daily_report 任务，让 web 面板增删立即生效
    sched.add_job(
        lambda: _sync_daily_jobs(sched, notifier),
        trigger="interval",
        seconds=60,
        next_run_time=datetime.now() + timedelta(seconds=1),
        id="sync_daily_jobs",
        max_instances=1,
        coalesce=True,
    )
    return sched
