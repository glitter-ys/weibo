from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select

from app.config import PositionConfig
from app.db import SessionLocal
from app.models import PriceTick
from app.rules.base import Alert


class DailyReportRule:
    """每日定时播报。不由价格 tick 触发，由 cron 触发。"""

    type = "daily_report"

    def __init__(self, name: str, cron: str, enabled: bool = True) -> None:
        self.name = name
        self.cron = cron
        self.enabled = enabled

    def compose(self, positions: list[PositionConfig]) -> Alert | None:
        """从数据库读取最近 24h 数据，组装播报。无数据返回 None。"""
        with SessionLocal() as s:
            latest: PriceTick | None = s.execute(
                select(PriceTick).order_by(PriceTick.ts.desc()).limit(1)
            ).scalar_one_or_none()
            if not latest:
                return None
            day_ago = latest.ts - timedelta(hours=24)
            window = s.execute(
                select(PriceTick).where(PriceTick.ts >= day_ago).order_by(PriceTick.ts.asc())
            ).scalars().all()

        if not window:
            return None

        price = latest.price_cny
        first = window[0].price_cny
        change_pct = (price - first) / first * 100 if first else 0.0
        high = max(t.price_cny for t in window)
        low = min(t.price_cny for t in window)

        lines = [
            f"### 📊 [每日播报] {self.name}",
            f"**Au99.99 当前：{price:.2f} 元/克**",
            f"24h 涨跌：**{change_pct:+.2f}%**（首 {first:.2f} → 现 {price:.2f}）",
            f"24h 区间：{low:.2f} ~ {high:.2f}",
        ]
        total_w = sum(p.weight_gram for p in positions)
        if total_w > 0:
            total_amt = sum(p.buy_price * p.weight_gram for p in positions)
            avg = total_amt / total_w
            pnl_pct = (price - avg) / avg * 100
            market_value = price * total_w
            cost = avg * total_w
            lines.append(
                f"持仓 {total_w:.2f}g，均价 {avg:.2f}，市值 {market_value:.2f}，"
                f"浮盈 **{pnl_pct:+.2f}%**（{market_value - cost:+.2f} 元）"
            )
        lines.append(f"时间：{datetime.now():%Y-%m-%d %H:%M:%S}")

        return Alert(
            rule_name=self.name,
            rule_type=self.type,
            price_cny=price,
            message="\n".join(lines),
        )
