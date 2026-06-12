from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass
class PriceQuote:
    source: str
    price_cny: float       # 元/克
    ts: datetime


class Fetcher(ABC):
    name: str

    @abstractmethod
    def fetch(self) -> PriceQuote:
        """返回最新一条 Au99.99 现货报价。失败抛异常。"""
