from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"


class FetchConfig(BaseModel):
    primary: Literal["akshare", "sina"] = "akshare"
    fallback: Literal["akshare", "sina"] | None = "sina"
    interval_trading_sec: int = 30
    interval_off_sec: int = 300
    skip_holidays: bool = True


class WeChatWorkConfig(BaseModel):
    webhook_key: str
    cooldown_sec: int = 1800


class DingTalkConfig(BaseModel):
    webhook: str                     # 完整 URL，含 ?access_token=...
    secret: str | None = None        # 加签密钥（建机器人选"加签"时拿到，以 SEC 开头）
    cooldown_sec: int = 1800


class NotifierConfig(BaseModel):
    dingtalk: DingTalkConfig | None = None
    wechat_work: WeChatWorkConfig | None = None

    def cooldown_sec(self) -> int:
        if self.dingtalk:
            return self.dingtalk.cooldown_sec
        if self.wechat_work:
            return self.wechat_work.cooldown_sec
        raise ValueError("notifier 至少要配置 dingtalk 或 wechat_work 之一")


class RuleConfig(BaseModel):
    type: Literal["threshold", "daily_report"]
    name: str
    enabled: bool = True
    # threshold
    above: float | None = None
    below: float | None = None
    # daily_report
    cron: str | None = None


class PositionConfig(BaseModel):
    buy_price: float
    weight_gram: float
    buy_time: date
    note: str = ""


class AppConfig(BaseModel):
    fetch: FetchConfig = Field(default_factory=FetchConfig)
    notifier: NotifierConfig
    rules: list[RuleConfig] = []
    positions: list[PositionConfig] = []


def load_config(path: Path | None = None) -> AppConfig:
    path = path or CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"配置文件不存在：{path}\n请先 `cp config.example.yaml config.yaml` 并填入 webhook key"
        )
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return AppConfig.model_validate(raw)
