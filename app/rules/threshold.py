from __future__ import annotations

from app.rules.base import Alert, EvalContext, TickRule


class ThresholdRule(TickRule):
    """突破价格阈值。above 和 below 至少配一个。

    触发语义：当前价穿越阈值时命中（结合 cooldown 避免反复推送）。
    - above=580：current >= 580 且 (无 prev 或 prev < 580) → 触发
    - below=550：current <= 550 且 (无 prev 或 prev > 550) → 触发
    """

    type = "threshold"

    def __init__(
        self,
        name: str,
        enabled: bool,
        cooldown_sec: int,
        above: float | None = None,
        below: float | None = None,
    ) -> None:
        super().__init__(name, enabled, cooldown_sec)
        if above is None and below is None:
            raise ValueError(f"threshold 规则 {name!r} 必须配置 above 或 below")
        self.above = above
        self.below = below

    def evaluate(self, ctx: EvalContext) -> Alert | None:
        price = ctx.quote.price_cny
        prev = ctx.prev_quote.price_cny if ctx.prev_quote else None

        if self.above is not None and price >= self.above and (prev is None or prev < self.above):
            return self._build_alert(ctx, direction="向上突破", level=self.above)

        if self.below is not None and price <= self.below and (prev is None or prev > self.below):
            return self._build_alert(ctx, direction="向下跌破", level=self.below)

        return None

    def _build_alert(self, ctx: EvalContext, direction: str, level: float) -> Alert:
        price = ctx.quote.price_cny
        lines = [
            f"### 🟢 [阈值提醒] {self.name}",
            f"**Au99.99 {direction} {level:.2f} 元/克**",
            f"当前价：**{price:.2f}** 元/克",
        ]
        avg = ctx.avg_cost()
        if avg:
            pnl_pct = (price - avg) / avg * 100
            lines.append(f"持仓均价：{avg:.2f}，浮盈 **{pnl_pct:+.2f}%**")
        lines.append(f"时间：{ctx.quote.ts:%Y-%m-%d %H:%M:%S}")
        return Alert(
            rule_name=self.name,
            rule_type=self.type,
            price_cny=price,
            message="\n".join(lines),
        )
