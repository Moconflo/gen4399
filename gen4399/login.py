"""登录：用账号密码换 4399 登录票据（Cookie）。

协议（2026-11-08 实测）::

    POST https://ptlogin.4399.com/ptlogin/login.do?v=1
    body: appId=u4399&username=<账号>&password=<AES 密文>&sec=1
    成功 → 下发 Pauth/Pauths/Uauth/Xauth/Puser/Pnick/Qnick/user_4399/
           ck_accname/ptusertype（只看名字，不看值）
    失败 → HTML 里 <div id="Msg">密码错误</div> 之类；页面出现「验证码」
           则判为 ``kind="captcha"``

注意：**不要**把 ``loginFrame.do`` 的全套隐藏域一起回传——实测那样会拿到
空白「4399提示」页（和注册路径同一个坑）；只发最小字段即可。

登录 POST 只发一次、不自动重试（``retry_policy`` 只对 GET 生效，而本函数只发
POST，所以传了也不会触发重试）。结果分类见 :func:`_classify`：有登录 Cookie
即成功；否则看 ``#Msg``（含「验证码」判 ``captcha``，其余判 ``rejected``）；
页面正文出现「验证码」也判 ``captcha``；都没有则 ``unknown``。

典型用途：注册完立刻验一次「这个号真的能登」，比只看注册响应更可靠::

    from gen4399 import login

    r = login("myaccount", "mypassword")
    r.ok        # True
    r.cookies   # ('Pauth', 'Uauth', ...)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from ._aes import encrypt_aes
from .remote import DEFAULT_APP_ID, DEFAULT_TIMEOUT, RetryPolicy, _http

__all__ = ["LoginResult", "login", "LOGIN_URL"]

#: 登录接口
LOGIN_URL = "https://ptlogin.4399.com/ptlogin/login.do?v=1"

#: 登录成功后 4399 会下发的 Cookie 名（只看名字，不看值）
_LOGIN_COOKIE_NAMES = (
    "Pauth", "Pauths", "Uauth", "Xauth", "Puser", "Pnick", "Qnick",
    "user_4399", "ck_accname", "ptusertype",
)

_MSG_RE = re.compile(
    r"""<div\b[^>]*\bid\s*=\s*["']Msg["'][^>]*>(.*?)</div>""", re.I | re.S
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

#: ``LoginResult.kind`` 的合法取值
LoginKind = Literal["success", "rejected", "captcha", "unknown"]


@dataclass(frozen=True, repr=False)
class LoginResult:
    """一次登录的结果（不含密码 / Cookie 值）。

    Attributes:
        ok: 是否登录成功；``bool(result)`` 也等于它。
        kind: ``success`` / ``rejected`` / ``captcha`` / ``unknown``。
        message: 人读说明；``rejected`` 时是服务端文案（如「密码错误」，截到
            200 字符）。
        username: 登录用的账号。
        app_id: 登录用的 appId。
        cookies: POST 之后会话里出现的登录 Cookie **名字**（不含值）。
        http_status: HTTP 状态码。

    Note:
        ``repr()`` / :meth:`to_dict` 不含密码与 Cookie 值，可安全写入日志。
    """

    ok: bool
    kind: LoginKind
    message: str
    username: str
    app_id: str = DEFAULT_APP_ID
    cookies: tuple[str, ...] = ()
    http_status: int | None = None

    def __bool__(self) -> bool:
        return self.ok

    def __repr__(self) -> str:
        return (
            f"LoginResult(kind={self.kind!r}, ok={self.ok!r}, "
            f"username={self.username!r}, app_id={self.app_id!r}, "
            f"cookies={self.cookies!r})"
        )

    def to_dict(self) -> dict[str, object]:
        """转成可 JSON 序列化的脱敏字典。"""
        return {
            "ok": self.ok,
            "kind": self.kind,
            "message": self.message,
            "username": self.username,
            "app_id": self.app_id,
            "cookies": list(self.cookies),
            "http_status": self.http_status,
        }


def _visible_text(fragment: str) -> str:
    """把 HTML 片段去掉标签并压成一行纯文本（未做 HTML 实体反转义）。"""
    return _WS_RE.sub(" ", _TAG_RE.sub("", fragment)).strip()


def _classify(body: str, cookies: tuple[str, ...]) -> tuple[LoginKind, bool, str]:
    """把登录响应分类成 ``(kind, ok, message)``。

    顺序：会话里出现登录 Cookie → ``success``；``#Msg`` 文案含「验证码」→
    ``captcha``、否则 → ``rejected``；正文含「验证码」→ ``captcha``；
    都没有 → ``unknown``（不下「密码错误」这类结论）。
    """
    if cookies:
        return "success", True, "登录成功（服务端已下发登录 Cookie：" + "、".join(cookies) + "）"
    match = _MSG_RE.search(body)
    if match:
        message = _visible_text(match.group(1))[:200]
        if "验证码" in message:
            return "captcha", False, message
        return "rejected", False, message
    if "验证码" in body:
        return "captcha", False, "服务端要求图形验证码，需人工处理"
    return "unknown", False, "无法判定登录结果（响应既无登录 Cookie 也无错误文案）"


def login(
    username: str,
    password: str,
    *,
    app_id: str = DEFAULT_APP_ID,
    timeout: float = DEFAULT_TIMEOUT,
    retry_policy: RetryPolicy | None = None,
    transport=None,
) -> LoginResult:
    """用账号密码登录 4399，返回 :class:`LoginResult`。

    只发一次 POST（不自动重试）；``password`` 在函数内部用
    :func:`gen4399._aes.encrypt_aes` 加密后提交，请求体只有 ``appId`` /
    ``username`` / ``password`` / ``sec=1`` 四个字段。

    Args:
        username: 4399 账号名（非空字符串）。
        password: 明文密码（非空字符串；函数内部 AES 加密后提交）。
        app_id: 业务方 appId，默认 ``u4399``。
        timeout: 单次请求超时（秒）；仅在没有 ``transport`` 时用于新建会话。
        retry_policy: GET 重试策略；本函数只发 POST，故该策略不会触发。
        transport: 可选的 :class:`~gen4399.transport.TransportOptions`
            （代理 / 随机 UA）；不给则内部新建 :class:`RemoteSession`。

    Returns:
        :class:`LoginResult`；``.ok`` 为 True 表示登录成功（会话里出现了登录
        Cookie）。``kind`` 为 ``captcha`` 时说明服务端要求图形验证码，本函数
        不处理验证码，需换别的方式登录。

    Raises:
        TypeError: ``username`` / ``password`` 不是非空字符串。
        RemoteError 子类: 网络失败（POST 不会自动重试）。
    """
    if not isinstance(username, str) or not username:
        raise TypeError("username 必须是非空 str")
    if not isinstance(password, str) or not password:
        raise TypeError("password 必须是非空 str")

    session = (
        transport.new_session()
        if transport is not None
        else _http.RemoteSession(timeout=timeout, policy=retry_policy)
    )
    payload = {
        "appId": app_id,
        "username": username,
        "password": encrypt_aes(password),
        "sec": "1",
    }
    response = session.post(LOGIN_URL, payload)
    cookies = tuple(
        name for name in _LOGIN_COOKIE_NAMES if name in session.cookies
    )
    kind, ok, message = _classify(response.body, cookies)
    return LoginResult(
        ok=ok,
        kind=kind,
        message=message,
        username=username,
        app_id=app_id,
        cookies=cookies,
        http_status=response.status,
    )
