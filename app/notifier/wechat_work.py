from __future__ import annotations

import argparse
import logging

import httpx

from app.notifier.base import Notifier

logger = logging.getLogger(__name__)

WEBHOOK_URL = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key={key}"


class WeChatWorkNotifier(Notifier):
    def __init__(self, webhook_key: str) -> None:
        if not webhook_key or webhook_key.startswith("REPLACE"):
            raise ValueError("企微 webhook_key 未配置，请在 config.yaml 填入真实 key")
        self.webhook_key = webhook_key

    def send(self, markdown: str) -> None:
        url = WEBHOOK_URL.format(key=self.webhook_key)
        payload = {"msgtype": "markdown", "markdown": {"content": markdown}}
        # trust_env=False 绕过系统代理（避免本地代理 TLS 拦截导致的 SSL 自签证书错误）
        with httpx.Client(timeout=10.0, trust_env=False) as client:
            resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        if data.get("errcode") != 0:
            raise RuntimeError(f"企微推送失败：{data}")
        logger.info("企微推送成功")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="发送一条测试消息")
    parser.add_argument("--message", default="**goldwatcher 自检**\n推送通道正常 ✅")
    args = parser.parse_args()

    from app.config import load_config

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    notifier = WeChatWorkNotifier(cfg.notifier.wechat_work.webhook_key)
    notifier.send(args.message)
    print("发送成功，请查看企业微信")


if __name__ == "__main__":
    main()
