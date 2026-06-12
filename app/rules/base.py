from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.fetcher.base import PriceQuote


@dataclass
class PositionView:
    """规则评估时只需要 buy_price 和 weight_gram，从 DB 或 YAML 都能装填。"""

    buy_price: float
    weight_gram: float


@dataclass
class Alert:
    rule_name: str
    rule_type: str
    price_cny: float
    message: str


@dataclass
class EvalContext:
    quote: PriceQuote
    prev_quote: PriceQuote | None
    positions: list[PositionView]

    def avg_cost(self) -> float | None:
        if not self.positions:
            return None
        total_w = sum(p.weight_gram for p in self.positions)
        if total_w <= 0:
            return None
        total_amt = sum(p.buy_price * p.weight_gram for p in self.positions)
        return total_amt / total_w


class TickRule(ABC):
    """每次拉到新价时触发的规则。"""

    type: str

    def __init__(self, name: str, enabled: bool, cooldown_sec: int) -> None:
        self.name = name
        self.enabled = enabled
        self.cooldown_sec = cooldown_sec
        self.last_fired_at: datetime | None = None

    def in_cooldown(self, now: datetime) -> bool:
        if self.last_fired_at is None:
            return False
        return now - self.last_fired_at < timedelta(seconds=self.cooldown_sec)

    def mark_fired(self, now: datetime) -> None:
        self.last_fired_at = now

    @abstractmethod
    def evaluate(self, ctx: EvalContext) -> Alert | None:
        """命中返回 Alert，否则返回 None。"""
