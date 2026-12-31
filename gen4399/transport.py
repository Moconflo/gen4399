"""传输层选项：超时、代理/代理池、随机 User-Agent 与 GET 重试策略。

把「怎么连」和「发什么」分开：:func:`submit_registration` 等函数只关心后者，
需要代理或换 UA 时传一个 :class:`TransportOptions` 即可。``retry_policy``
只作用于 GET；POST 永远只尝试一次（见 :class:`~gen4399.remote.RemoteSession`）。

>>> from gen4399.transport import TransportOptions
>>> from gen4399.proxy import ProxyPool
>>> opts = TransportOptions(proxy="127.0.0.1:8080", random_user_agent=True)
>>> opts.pick_proxy()
'http://127.0.0.1:8080'
"""

from __future__ import annotations

from dataclasses import dataclass

from .proxy import ProxyError, ProxyPool, normalize_proxy
from .remote import DEFAULT_TIMEOUT, RemoteError, RetryPolicy, _http
from .ua import random_user_agent

__all__ = ["TransportOptions", "build_transport"]


@dataclass(frozen=True)
class TransportOptions:
    """一次调用使用的传输配置。

    Attributes:
        timeout: 单次请求超时（秒）。
        proxy: 单个 HTTP(S) 代理；与 ``proxy_pool`` 互斥，二者同时给会抛
            :class:`ValueError`。``host:port`` 会被归一化成
            ``http://host:port``。
        proxy_pool: 代理池；每次 :meth:`pick_proxy` 按池的策略取一个
            （``round-robin`` 或 ``random``）。
        random_user_agent: 是否为每个会话随机生成 User-Agent；默认 False
            时使用 :data:`~gen4399.remote.DEFAULT_USER_AGENT`。
        retry_policy: GET 重试策略；``None`` 时 :class:`RemoteSession` 使用
            :data:`~gen4399.remote.DEFAULT_FETCH_RETRY_POLICY`。POST 永远单次，
            不受它影响。
        sticky: 是否「粘住」代理池里第一次取到的代理，直到调用
            :meth:`reset_sticky`。默认 False（每次 :meth:`pick_proxy` 都向代理池
            要下一个）。只对 ``proxy_pool`` 生效；单个 ``proxy`` 本来就是固定的。
        verify_proxy: 建会话前先用 GET ``verify_url`` 探活；探测失败且还有
            代理池可用时换下一个代理重试。只对非空代理生效（直连不会探测），
            全部失败后抛 :class:`ProxyError`。
        verify_url: 探活用的地址，默认 ``https://www.4399.com/``。
    """

    timeout: float = DEFAULT_TIMEOUT
    proxy: str | None = None
    proxy_pool: ProxyPool | None = None
    random_user_agent: bool = False
    retry_policy: RetryPolicy | None = None
    sticky: bool = False
    verify_proxy: bool = False
    verify_url: str = "https://www.4399.com/"

    def __post_init__(self) -> None:
        if not isinstance(self.timeout, (int, float)) or isinstance(self.timeout, bool):
            raise TypeError("timeout 必须是数字")
        if self.timeout <= 0:
            raise ValueError("timeout 必须 > 0")
        if self.proxy is not None:
            object.__setattr__(self, "proxy", normalize_proxy(self.proxy))
        if self.proxy_pool is not None and not isinstance(self.proxy_pool, ProxyPool):
            raise TypeError("proxy_pool 必须是 ProxyPool")
        if self.proxy is not None and self.proxy_pool is not None:
            raise ValueError("proxy 与 proxy_pool 只能二选一（池优先，不必同时给）")
        # frozen dataclass 里放一个可变小容器，用来缓存 sticky 选中的代理
        object.__setattr__(self, "_sticky_slot", [None])

    def pick_proxy(self) -> str | None:
        """按配置取本次要用的代理（没有则 ``None`` = 直连）。

        ``proxy_pool`` 为空时直接返回 ``proxy``（可能是 ``None``）。
        ``sticky=True`` 时第一次从池里选中的代理会被缓存，之后一直返回它，
        直到调用 :meth:`reset_sticky`；``sticky=False`` 时每次调用都会向池要
        下一个。
        """
        if self.proxy_pool is None:
            return self.proxy
        if not self.sticky:
            return self.proxy_pool.next()
        slot = self._sticky_slot
        if slot[0] is None:
            slot[0] = self.proxy_pool.next()
        return slot[0]

    def reset_sticky(self) -> None:
        """清掉 sticky 缓存（下次 :meth:`pick_proxy` 会重新选一个代理）。"""
        self._sticky_slot[0] = None

    def _make_session(self, proxy: str | None, referer: str | None):
        kwargs = {
            "timeout": self.timeout,
            "policy": self.retry_policy,
            "proxy": proxy,
            "user_agent": random_user_agent() if self.random_user_agent else None,
        }
        if referer is not None:
            kwargs["referer"] = referer
        return _http.RemoteSession(**kwargs)

    def _probe(self, session) -> bool:
        try:
            session.get(self.verify_url)
            return True
        except RemoteError:
            return False

    def new_session(self, *, referer: str | None = None) -> "_http.RemoteSession":
        """按配置创建一个新的 :class:`RemoteSession`。

        每次调用都会按 :meth:`pick_proxy` 取代理（并可能生成新的随机 UA），
        ``referer`` 透传给会话。

        开了 ``verify_proxy`` 且取到代理时，会先用 GET ``verify_url`` 探活
        （返回 2xx 才算成功，探活本身也走该会话的 GET 重试策略）；失败就重新
        取代理再试。使用代理池时最多尝试 ``len(proxy_pool)`` 次
        （``random`` 策略下不保证覆盖每个代理；``sticky=True`` 时每次失败会先
        :meth:`reset_sticky`），全部不通抛 :class:`ProxyError`。只有一个固定
        代理时只探测一次。直连（代理为 ``None``）时不会探测。
        """
        proxy = self.pick_proxy()
        session = self._make_session(proxy, referer)
        if not self.verify_proxy or proxy is None:
            return session

        tries = len(self.proxy_pool) if self.proxy_pool is not None else 1
        for attempt in range(max(1, tries)):
            if self._probe(session):
                return session
            if self.proxy_pool is None:
                break
            if self.sticky:
                self.reset_sticky()
            proxy = self.pick_proxy()
            session = self._make_session(proxy, referer)
        raise ProxyError(
            f"代理不可用（已尝试 {max(1, tries)} 个，探活地址 {self.verify_url}）"
        )


def build_transport(
    *,
    proxy: str | None = None,
    proxy_file: str | None = None,
    proxy_strategy: str = "round-robin",
    random_user_agent: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
    retry_policy: RetryPolicy | None = None,
    sticky: bool = False,
    verify_proxy: bool = False,
) -> TransportOptions | None:
    """按「命令行式」参数拼一个 :class:`TransportOptions`。

    ``proxy`` 与 ``proxy_file`` 都没有、且 ``random_user_agent=False`` 时返回
    ``None``，调用方据此走默认会话。注意：只给 ``timeout`` / ``retry_policy``
    / ``sticky`` / ``verify_proxy`` 而没有代理或随机 UA 时同样返回 ``None``，
    这些设置随之不会生效。

    Args:
        proxy: 单个代理 URL。
        proxy_file: 代理池文件路径。与 ``proxy`` 互斥；同时给出时
            :class:`TransportOptions` 会抛 :class:`ValueError`。
        proxy_strategy: 代理池取用策略，只接受 ``round-robin`` / ``random``。
        random_user_agent: 是否每个会话随机 UA。
        timeout: 单次请求超时。
        retry_policy: GET 重试策略（POST 永远单次）。
        sticky: 是否粘住代理池里第一次选中的代理。
        verify_proxy: 建会话前是否先探活代理。

    Raises:
        ProxyError: 代理不合法、代理池为空，或 ``proxy_strategy`` 不在允许值内。
        OSError: 代理文件读不了。
        ValueError: ``proxy`` 与 ``proxy_file`` 同时给出。
    """
    pool = None
    if proxy_file:
        pool = ProxyPool.from_file(proxy_file, strategy=proxy_strategy)
    if not proxy and pool is None and not random_user_agent:
        return None
    return TransportOptions(
        timeout=timeout,
        proxy=proxy,
        proxy_pool=pool,
        random_user_agent=random_user_agent,
        retry_policy=retry_policy,
        sticky=sticky,
        verify_proxy=verify_proxy,
    )
