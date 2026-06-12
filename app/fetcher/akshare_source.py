from __future__ import annotations

import argparse
import logging
from datetime import datetime

from app.fetcher.base import Fetcher, PriceQuote

logger = logging.getLogger(__name__)


class AkshareFetcher(Fetcher):
    name = "akshare"

    def fetch(self) -> PriceQuote:
        import akshare as ak

        # 主路径：上金所现货实时报价
        # 不同 akshare 版本函数名略有差异，按可用性逐个尝试
        df = None
        last_err: Exception | None = None
        for attr in ("spot_quotations_sge", "spot_hist_sge"):
            fn = getattr(ak, attr, None)
            if fn is None:
                continue
            try:
                df = fn(symbol="Au99.99") if attr == "spot_quotations_sge" else fn(symbol="Au99.99")
                if df is not None and len(df) > 0:
                    break
            except Exception as e:  # noqa: BLE001
                last_err = e
                logger.debug("akshare.%s 失败：%s", attr, e)
                df = None
        if df is None or len(df) == 0:
            raise RuntimeError(f"akshare 无法获取 Au99.99 报价（尝试多个函数均失败）：{last_err}")

        # 取最后一行，找一个看起来像"现价/收盘价"的字段
        row = df.iloc[-1]
        price = None
        for col in ("现价", "最新价", "收盘价", "收盘", "close", "price"):
            if col in row.index:
                try:
                    price = float(row[col])
                    break
                except (TypeError, ValueError):
                    continue
        if price is None:
            # 兜底：取所有数值列里最像价格的一个（300~1500 元/克范围）
            for col in row.index:
                try:
                    v = float(row[col])
                    if 300 <= v <= 1500:
                        price = v
                        break
                except (TypeError, ValueError):
                    continue
        if price is None:
            raise RuntimeError(f"akshare 返回结果无法解析出价格字段，columns={list(df.columns)}")

        return PriceQuote(source=self.name, price_cny=price, ts=datetime.now())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    quote = AkshareFetcher().fetch()
    print(f"OK source={quote.source} price={quote.price_cny:.2f} 元/克 ts={quote.ts:%Y-%m-%d %H:%M:%S}")
    if args.test:
        if not (300 <= quote.price_cny <= 1500):
            raise SystemExit(f"价格 {quote.price_cny} 不在合理区间，请检查数据源")


if __name__ == "__main__":
    main()
