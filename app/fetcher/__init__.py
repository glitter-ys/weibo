from app.fetcher.base import Fetcher, PriceQuote


def build_fetcher(name: str) -> Fetcher:
    # 懒导入避免 `python -m app.fetcher.xxx` 触发 runpy 双加载警告
    if name == "akshare":
        from app.fetcher.akshare_source import AkshareFetcher
        return AkshareFetcher()
    if name == "sina":
        from app.fetcher.sina_source import SinaFetcher
        return SinaFetcher()
    raise ValueError(f"未知数据源：{name}")


__all__ = ["Fetcher", "PriceQuote", "build_fetcher"]
