from __future__ import annotations

from app.rules.base import Alert, EvalContext, TickRule


class CostBasedRule(TickRule):
    """相对持仓均价的止盈/止损。take_profit_pct 和 stop_loss_pct 至少配一个。

    - take_profit_pct=5：当现价比均价高 5% 时触发（止盈）
    - stop_loss_pct=3：当现价比均价低 3% 时触发（止损）
    """

    type = "cost_based"

    def __init__(
        self,
        name: str,
        enabled: bool,
        cooldown_sec: int,
        take_profit_pct: float | None = None,
        stop_loss_pct: float | None = None,
    ) -> None:
        super().__init__(name, enabled, cooldown_sec)
        if take_profit_pct is None and stop_loss_pct is None:
            raise ValueError(f"cost_based 规则 {name!r} 必须配 take_profit_pct 或 stop_loss_pct")
        if take_profit_pct is not None and take_profit_pct <= 0:
            raise ValueError("take_profit_pct 必须 > 0")
        if stop_loss_pct is not None and stop_loss_pct <= 0:
            raise ValueError("stop_loss_pct 必须 > 0（用正数表示亏损百分比）")
        self.take_profit_pct = take_profit_pct
        self.stop_loss_pct = stop_loss_pct

    def evaluate(self, ctx: EvalContext) -> Alert | None:
        avg = ctx.avg_cost()
        if not avg:
            return None
        price = ctx.quote.price_cny
        pnl_pct = (price - avg) / avg * 100

        if self.take_profit_pct is not None and pnl_pct >= self.take_profit_pct:
            return self._build_alert(ctx, avg, pnl_pct, kind="take_profit")
        if self.stop_loss_pct is not None and pnl_pct <= -self.stop_loss_pct:
            return self._build_alert(ctx, avg, pnl_pct, kind="stop_loss")
        return None

    def _build_alert(self, ctx: EvalContext, avg: float, pnl_pct: float, kind: str) -> Alert:
        price = ctx.quote.price_cny
        total_w = sum(p.weight_gram for p in ctx.positions)
        title = "🎯 [止盈提醒]" if kind == "take_profit" else "🛑 [止损提醒]"
        lines = [
            f"### {title} {self.name}",
            f"**当前浮盈 {pnl_pct:+.2f}%**",
            f"现价 {price:.2f} vs 均价 {avg:.2f} 元/克",
            f"持仓 {total_w:.2f}g，盈亏 {(price - avg) * total_w:+.2f} 元",
            f"时间：{ctx.quote.ts:%Y-%m-%d %H:%M:%S}",
        ]
        return Alert(
            rule_name=self.name,
            rule_type=self.type,
            price_cny=price,
            message="\n".join(lines),
        )
