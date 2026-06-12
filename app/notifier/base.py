from __future__ import annotations

from abc import ABC, abstractmethod


class Notifier(ABC):
    @abstractmethod
    def send(self, markdown: str) -> None:
        """发送 markdown 消息，失败抛异常。"""
