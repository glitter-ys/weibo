"""上海黄金交易所交易时段判断。

Au99.99 现货交易时段：
- 白盘：09:00 - 15:30（中午 11:30-13:30 休市，但行情仍在更新，保守起见整段视作交易时段）
- 夜盘：20:00 - 次日 02:30
节假日全天休市。
"""
from __future__ import annotations

from datetime import date, datetime, time


def _is_workday(d: date) -> bool:
    """节假日判断：优先用 chinese_calendar，失败降级为只判周末。"""
    try:
        import chinese_calendar

        return chinese_calendar.is_workday(d)
    except Exception:  # noqa: BLE001
        return d.weekday() < 5


def is_trading_now(now: datetime | None = None, skip_holidays: bool = True) -> bool:
    now = now or datetime.now()

    # 夜盘跨日，凌晨 00:00-02:30 算作前一天夜盘的延续
    t = now.time()
    if time(0, 0) <= t <= time(2, 30):
        prev = now.date().fromordinal(now.date().toordinal() - 1)
        return (not skip_holidays) or _is_workday(prev)

    if skip_holidays and not _is_workday(now.date()):
        return False

    if time(9, 0) <= t <= time(15, 30):
        return True
    if time(20, 0) <= t <= time(23, 59, 59):
        return True
    return False
