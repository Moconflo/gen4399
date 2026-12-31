"""调用 4399 官方接口的公开入口（保留 ``gen4399.remote`` 导入路径）。

传输与响应解析在 :mod:`gen4399.remote._http`，取号 / 查重 / 账号生成在
:mod:`gen4399.remote._api`；这里把两边的公共名字重新导出，方便
``from gen4399.remote import ...``。``__all__`` 列出的名字是公开 API；
``_http_get`` 等以 ``_`` 开头的名字只作兼容导出，不属于稳定接口。
"""

from __future__ import annotations

from . import _api, _http
from ._api import (
    Account,
    AvailabilityKind,
    UsernameAvailability,
    check_username,
    fetch_suggested_username,
    fetch_suggested_usernames,
    generate_account,
    generate_available_username,
    is_username_available,
)
from ._http import (
    DEFAULT_APP_ID,
    DEFAULT_CHECK_RETRY_POLICY,
    DEFAULT_FETCH_RETRY_POLICY,
    DEFAULT_REFERER,
    DEFAULT_RETRY_POLICY,
    DEFAULT_TIMEOUT,
    DEFAULT_USER_AGENT,
    IS_EXIST_URL,
    MAX_BODY_BYTES,
    REGISTER_URL,
    REG_FRAME_URL,
    HttpResponse,
    RegFormSnapshot,
    RemoteError,
    RemoteHTTPError,
    RemoteParseError,
    RemoteSession,
    RemoteTimeoutError,
    RetryPolicy,
    _http_get,
    _http_get_once,
    _parse_retry_after,
    _parse_suggested_username,
    parse_registration_form,
)

__all__ = [
    "REG_FRAME_URL",
    "REGISTER_URL",
    "DEFAULT_REFERER",
    "IS_EXIST_URL",
    "DEFAULT_APP_ID",
    "DEFAULT_TIMEOUT",
    "DEFAULT_USER_AGENT",
    "MAX_BODY_BYTES",
    "RetryPolicy",
    "DEFAULT_RETRY_POLICY",
    "DEFAULT_FETCH_RETRY_POLICY",
    "DEFAULT_CHECK_RETRY_POLICY",
    "RemoteError",
    "RemoteTimeoutError",
    "RemoteHTTPError",
    "RemoteParseError",
    "HttpResponse",
    "RegFormSnapshot",
    "RemoteSession",
    "parse_registration_form",
    "UsernameAvailability",
    "AvailabilityKind",
    "Account",
    "fetch_suggested_username",
    "fetch_suggested_usernames",
    "check_username",
    "is_username_available",
    "generate_available_username",
    "generate_account",
]
