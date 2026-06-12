from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import logging
import time
import urllib.parse

import httpx

from app.notifier.base import Notifier

logger = logging.getLogger(__name__)


class DingTalkNotifier(Notifier):
    """钉钉群机器人 webhook 推送。

    安全方式三选一（建群机器人时选）：
    1. 加签：本类自动用 secret 算 HMAC-SHA256 拼到 URL（推荐，最严密）
    2. 自定义关键词：消息内容必须包含关键词，本类在每条消息前加固定前缀 "[金价提醒]"
    3. IP 白名单：本地无固定 IP 不建议
    """

    KEYWORD = "[金价提醒]"

    def __init__(self, webhook: str, secret: str | None = None) -> None:
        if not webhook or "REPLACE" in webhook:
            raise ValueError("钉钉 webhook 未配置，请在 config.yaml 填入真实 URL")
        if "access_token=" not in webhook:
            raise ValueError("webhook 应为完整 URL，形如 https://oapi.dingtalk.com/robot/send?access_token=...")
        self.webhook = webhook
        self.secret = secret or None

    def _signed_url(self) -> str:
        if not self.secret:
            return self.webhook
        ts = str(round(time.time() * 1000))
        string_to_sign = f"{ts}\n{self.secret}".encode()
        digest = hmac.new(self.secret.encode(), string_to_sign, hashlib.sha256).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(digest))
        sep = "&" if "?" in self.webhook else "?"
        return f"{self.webhook}{sep}timestamp={ts}&sign={sign}"

    def send(self, markdown: str) -> None:
        url = self._signed_url()
        title = "金价提醒"
        # 兼容"自定义关键词"模式：确保正文里包含关键词
        body = markdown if self.KEYWORD in markdown else f"{self.KEYWORD}\n\n{markdown}"
        payload = {
            "msgtype": "markdown",
            "markdown": {"title": title, "text": body},
        }
        # trust_env=False 绕开本地代理 env vars，避免 TLS 拦截
        with httpx.Client(timeout=10.0, trust_env=False) as client:
            resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        if data.get("errcode") != 0:
            raise RuntimeError(f"钉钉推送失败：{data}")
        logger.info("钉钉推送成功")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--message", default="**goldwatcher 自检**\n推送通道正常 ✅")
    args = parser.parse_args()

    from app.config import load_config

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    if cfg.notifier.dingtalk is None:
        raise SystemExit("config.yaml 未配置 notifier.dingtalk")
    notifier = DingTalkNotifier(
        webhook=cfg.notifier.dingtalk.webhook,
        secret=cfg.notifier.dingtalk.secret,
    )
    notifier.send(args.message)
    print("发送成功，请查看钉钉")


if __name__ == "__main__":
    main()
