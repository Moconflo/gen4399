"""代理池：URL 归一化、代理池与取用策略。

只支持 http/https 代理。取用策略只有 ``round-robin``（默认）与 ``random``
两种；其它值构造时就会抛 :class:`ProxyError`。
"""

from __future__ import annotations

import os
import random
import threading
import urllib.parse
from collections.abc import Iterable, Iterator, Sequence

from .core import Gen4399Error

__all__ = ["ProxyError", "ProxyPool", "normalize_proxy"]


class ProxyError(Gen4399Error):
    """代理配置不合法。"""


def normalize_proxy(raw: str) -> str:
    """把 ``host:port`` / ``scheme://host:port`` 归一化成 urllib 能用的 URL。

    没有协议时补 ``http://``；保留 ``user:pass@`` 认证信息；路径、查询串和
    片段会被丢掉（只留 ``scheme://netloc``）。

    Raises:
        ProxyError: 空串、协议不是 http/https、缺少主机或端口。
    """
    text = (raw or "").strip()
    if not text:
        raise ProxyError("代理不能为空")
    if "://" not in text:
        text = "http://" + text
    parts = urllib.parse.urlsplit(text)
    if parts.scheme not in ("http", "https"):
        raise ProxyError(f"只支持 http/https 代理：{raw!r}")
    if not parts.hostname or not parts.port:
        raise ProxyError(f"代理需要 host:port：{raw!r}")
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, "", "", "")
    )


class ProxyPool:
    """一组代理，按策略取用。

    构造时逐个归一化并保留原顺序（重复项不会被去掉）。空池、非法代理或
    非法策略都会抛 :class:`ProxyError`。

    >>> pool = ProxyPool(["127.0.0.1:8080", "http://127.0.0.1:8081"])
    >>> pool.next()
    'http://127.0.0.1:8080'
    """

    def __init__(
        self,
        proxies: Iterable[str],
        *,
        strategy: str = "round-robin",
        rng: random.Random | None = None,
    ) -> None:
        """构造代理池。

        Args:
            proxies: 代理字符串（``host:port`` 或完整 URL），空白项会被忽略。
            strategy: ``round-robin``（默认）或 ``random``。
            rng: ``random`` 策略使用的随机源；默认用模块级 ``random``。

        Raises:
            ProxyError: 没有有效代理，或 ``strategy`` 不是允许的两种取值。
        """
        items = [normalize_proxy(p) for p in proxies if str(p).strip()]
        if not items:
            raise ProxyError("代理池为空")
        if strategy not in ("round-robin", "random"):
            raise ProxyError("strategy 只能是 round-robin 或 random")
        self._items = tuple(items)
        self._strategy = strategy
        self._rng = rng or random
        self._index = 0
        #: 保护 round-robin 的共享下标；``random`` 分支不经过这把锁，
        #: 传入自定义 rng 时需由调用方自行保证线程安全。
        self._lock = threading.Lock()

    @classmethod
    def from_lines(
        cls,
        lines: Sequence[str],
        *,
        strategy: str = "round-robin",
        rng: random.Random | None = None,
    ) -> "ProxyPool":
        """从文本行构造；空行与 ``#`` 开头的注释行会跳过。"""
        cleaned = [
            line.strip()
            for line in lines
            if line.strip() and not line.strip().startswith("#")
        ]
        return cls(cleaned, strategy=strategy, rng=rng)

    @classmethod
    def from_file(
        cls,
        path: "str | os.PathLike[str]",
        *,
        strategy: str = "round-robin",
        encoding: str = "utf-8",
        rng: random.Random | None = None,
    ) -> "ProxyPool":
        """从文件读取（一行一个代理，``#`` 注释跳过）。"""
        with open(path, encoding=encoding) as fh:
            return cls.from_lines(fh.readlines(), strategy=strategy, rng=rng)

    def __len__(self) -> int:
        """池中代理数量。"""
        return len(self._items)

    def __iter__(self) -> Iterator[str]:
        """按插入顺序迭代全部代理（不消耗轮换下标）。"""
        return iter(self._items)

    def next(self) -> str:
        """按策略取下一个代理。

        ``round-robin`` 在锁内推进共享下标；``random`` 直接调用 ``self._rng``
        的 ``choice``（默认是模块级 ``random``）。传入自定义 rng 时不保证
        线程安全。
        """
        if self._strategy == "random":
            return self._rng.choice(self._items)
        with self._lock:
            value = self._items[self._index % len(self._items)]
            self._index += 1
        return value
