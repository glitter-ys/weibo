from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import rule_store
from app.api import alerts as alerts_api
from app.api import positions as positions_api
from app.api import prices as prices_api
from app.api import rules as rules_api
from app.api import status as status_api
from app.config import AppConfig, load_config
from app.db import init_db
from app.fetcher import build_fetcher
from app.notifier.base import Notifier
from app.notifier.dingtalk import DingTalkNotifier
from app.notifier.wechat_work import WeChatWorkNotifier
from app.scheduler import build_scheduler

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def _build_notifier(cfg: AppConfig) -> Notifier:
    nc = cfg.notifier
    if nc.dingtalk:
        return DingTalkNotifier(webhook=nc.dingtalk.webhook, secret=nc.dingtalk.secret)
    if nc.wechat_work:
        return WeChatWorkNotifier(nc.wechat_work.webhook_key)
    raise ValueError("notifier 至少要配置 dingtalk 或 wechat_work 之一")


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = load_config()
    init_db()
    rule_store.bootstrap_from_yaml(cfg)

    primary = build_fetcher(cfg.fetch.primary)
    fallback = build_fetcher(cfg.fetch.fallback) if cfg.fetch.fallback else None
    notifier = _build_notifier(cfg)
    sched = build_scheduler(cfg, primary, fallback, notifier)
    sched.start()

    app.state.cfg = cfg
    app.state.sched = sched
    app.state.notifier_name = notifier.__class__.__name__
    logger.info(
        "服务启动：primary=%s fallback=%s notifier=%s",
        cfg.fetch.primary,
        cfg.fetch.fallback,
        notifier.__class__.__name__,
    )
    try:
        yield
    finally:
        sched.shutdown(wait=False)
        logger.info("scheduler 已停止")


def create_app() -> FastAPI:
    app = FastAPI(title="goldwatcher", lifespan=lifespan)
    app.include_router(status_api.router)
    app.include_router(prices_api.router)
    app.include_router(rules_api.router)
    app.include_router(positions_api.router)
    app.include_router(alerts_api.router)
    # 静态前端挂在最后做兜底，否则会吃掉 /api/*
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
    return app


app = create_app()
