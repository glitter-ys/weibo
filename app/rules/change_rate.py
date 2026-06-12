from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import PriceTick
from app.rules.base import Alert, EvalContext, TickRule


class ChangeRateRule(TickRule):
    """窗口内涨跌幅突破。窗口 window_min 分钟内涨跌幅 ≥ threshold_pct 即触发。

    direction:
      - "both"（默认）：涨或跌都触发
      - "up"：只在上涨突破时触发
      - "down"：只在下跌突破时触发
    """

    type = "change_rate"

    def __init__(
        self,
        name: str,
        enabled: bool,
        cooldown_sec: int,
        window_min: int,
        threshold_pct: float,
        direction: str = "both",
    ) -> None:
        super().__init__(name, enabled, cooldown_sec)
        if window_min <= 0:
            raise ValueError("window_min 必须 > 0")
        if threshold_pct <= 0:
            raise ValueError("threshold_pct 必须 > 0")
        if direction not in ("both", "up", "down"):
            raise ValueError(f"direction 必须是 both/up/down，收到 {direction!r}")
        self.window_min = window_min
        self.threshold_pct = threshold_pct
        self.direction = direction

    def evaluate(self, ctx: EvalContext) -> Alert | None:
        cutoff = ctx.quote.ts - timedelta(minutes=self.window_min)
        with SessionLocal() as s:
            baseline: PriceTick | None = s.execute(
                select(PriceTick)
                .where(PriceTick.ts <= cutoff)
                .order_by(PriceTick.ts.desc())
                .limit(1)
            ).scalar_one_or_none()
        # 没有足够历史数据，跳过
        if baseline is None or baseline.price_cny <= 0:
            return None

        change_pct = (ctx.quote.price_cny - baseline.price_cny) / baseline.price_cny * 100
        abs_change = abs(change_pct)
        if abs_change < self.threshold_pct:
            return None
        if self.direction == "up" and change_pct < 0:
            return None
        if self.direction == "down" and change_pct > 0:
            return None

        arrow = "📈" if change_pct > 0 else "📉"
        verb = "急涨" if change_pct > 0 else "急跌"
        lines = [
            f"### {arrow} [涨跌幅提醒] {self.name}",
            f"**{self.window_min} 分钟内{verb} {change_pct:+.2f}%**",
            f"从 {baseline.price_cny:.2f} → {ctx.quote.price_cny:.2f} 元/克",
        ]
        avg = ctx.avg_cost()
        if avg:
            pnl_pct = (ctx.quote.price_cny - avg) / avg * 100
            lines.append(f"持仓均价：{avg:.2f}，浮盈 **{pnl_pct:+.2f}%**")
        lines.append(f"时间：{ctx.quote.ts:%Y-%m-%d %H:%M:%S}")
        return Alert(
            rule_name=self.name,
            rule_type=self.type,
            price_cny=ctx.quote.price_cny,
            message="\n".join(lines),
        )
