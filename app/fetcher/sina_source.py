from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime

import httpx

from app.fetcher.base import Fetcher, PriceQuote

logger = logging.getLogger(__name__)

# 新浪黄金 T+D 实时报价，必须带 Referer，GBK 编码
# 字段顺序参考 sina 历史约定：name,time,bid,ask,...,last,...,high,low,...
URL = "https://hq.sinajs.cn/list=gds_AUTD"
HEADERS = {
    "Referer": "https://finance.sina.com.cn",
    "User-Agent": "Mozilla/5.0",
}

# 在 macOS 上 httpx/httpcore 偶发 [Errno 9] Bad file descriptor，加重试规避
_RETRIES = 3
_RETRY_BACKOFF = 0.5


def _http_get(url: str) -> httpx.Response:
    last_err: Exception | None = None
    for attempt in range(1, _RETRIES + 1):
        try:
            with httpx.Client(headers=HEADERS, timeout=10.0, trust_env=False) as client:
                resp = client.get(url)
            resp.raise_for_status()
            return resp
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            last_err = e
            logger.warning("sina 请求失败（第 %d/%d 次）：%s", attempt, _RETRIES, e)
            if attempt < _RETRIES:
                time.sleep(_RETRY_BACKOFF * attempt)
    raise RuntimeError(f"sina 请求重试 {_RETRIES} 次后仍失败：{last_err}")


class SinaFetcher(Fetcher):
    """以黄金 T+D 作为 Au99.99 的近似（走势同步，绝对价有微小溢价）。"""

    name = "sina"

    def fetch(self) -> PriceQuote:
        resp = _http_get(URL)
        text = resp.content.decode("gbk", errors="ignore")
        # 形如：var hq_str_gds_AUTD="黄金延期,...,价格,..."
        if "=" not in text or '"' not in text:
            raise RuntimeError(f"sina 返回格式异常：{text[:120]}")
        payload = text.split('"', 2)[1]
        fields = payload.split(",")
        if len(fields) < 10:
            raise RuntimeError(f"sina 字段不足，原文：{payload}")

        # 在 fields 里挑一个落在合理价格区间的数作为现价
        price = None
        for f in fields:
            try:
                v = float(f)
            except ValueError:
                continue
            if 300 <= v <= 1500:
                price = v
                break
        if price is None:
            raise RuntimeError(f"sina 字段中找不到合理金价：{fields}")

        return PriceQuote(source=self.name, price_cny=price, ts=datetime.now())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    quote = SinaFetcher().fetch()
    print(f"OK source={quote.source} price={quote.price_cny:.2f} 元/克 ts={quote.ts:%Y-%m-%d %H:%M:%S}")
    if args.test and not (300 <= quote.price_cny <= 1500):
        raise SystemExit(f"价格 {quote.price_cny} 不在合理区间")


if __name__ == "__main__":
    main()
