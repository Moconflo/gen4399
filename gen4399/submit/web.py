"""web 路径（``web.4399.com``，DES 加密 + JSONP 响应）。

流程：GET 注册页 → GET ``_c=reg&_a=checkUser`` 前置校验用户名（type=user）→
GET ``_c=login&_a=checkUser`` 取 ``encryptCode`` → 用 ``encode_4399``（DES）加密
``login_password`` / ``relogin_pwd`` → GET ``/?_c=reg&jsoncallback=?``（JSONP，按
``state/code/msg`` 判定）→ 默认成功后 GET ``https://u.4399.com/`` 复核账号。

服务端返回 ``code=200``（风控要求图形验证码）时，若提供了 ``captcha`` 回调，
则「GET 150×45 验证码图 → 识别 → GET ``verifyCode`` 校验 → **重新取 encryptCode
并重新加密** → 带 ``chk_code`` 重提交」，最多 ``captcha_attempts`` 轮（默认 3）。
校验结果会通过 :func:`gen4399.submit._common.notify_captcha_feedback` 回告给
支持自学习的识别器。注册请求只发一次、不自动重试。
"""

from __future__ import annotations

import time
import urllib.parse

from .._captcha import CaptchaSolver
from .._des import encode_4399
from .._submit_classify import _classify_web_response, _parse_jsonp
from .._submit_types import (
    SubmitKind,
    SubmitResult,
    _final_result,
    _page_excerpt,
    _redact_text,
    mask_proxy,
)
from ..registration import RegistrationBundle
from ..transport import TransportOptions
from ..remote import RemoteError, RemoteParseError, RetryPolicy, _http
from . import (
    WEB_CAPTCHA_API,
    WEB_CHECK_USER_API,
    WEB_REG_API,
    WEB_REG_PAGE_URL,
    WEB_VALIDATE_USER_API,
    WEB_VERIFY_CODE_API,
    _WEB_ENCRYPTED_FIELDS,
    ResponseHook,
)
from . import _common
from ._common import (
    _LOGIN_COOKIE_NAMES,
    jsonp_callback,
    present_login_cookies,
)

__all__ = ["submit_web"]


def _web_get_reg(
    session: "_http.RemoteSession",
    payload: dict[str, str],
    on_response: ResponseHook | None,
) -> "_http.HttpResponse":
    """发送一次 web 注册 GET（JSONP；**单次**，不自动重试）。

    浏览器通过 ``$.getJSON`` 以 GET 提交表单字段；字段走 query，不放在请求体。
    JSONP 回调名用 :func:`jsonp_callback` 现生成；``on_response`` 若给了就在
    GET 之后调用（回调抛异常会向上传播，此时 GET 已发出）。
    """
    params = dict(payload)
    params["jsoncallback"] = jsonp_callback("gen4399reg")
    endpoint = f"{WEB_REG_API}&{urllib.parse.urlencode(params)}"
    # 注册 GET 可能已建号，必须单次尝试，不能走会话的 GET 重试策略
    get_once = getattr(session, "get_once", None)
    response = get_once(endpoint) if get_once is not None else session.get(endpoint)
    if on_response is not None:
        on_response(response)
    return response


def _web_validate_username(
    session: "_http.RemoteSession", username: str
) -> tuple[bool, str, "_http.HttpResponse"]:
    """提交前调用浏览器同款用户名校验（``_c=reg&_a=checkUser&type=user``）。"""
    query = urllib.parse.urlencode({
        "jsoncallback": jsonp_callback("gen4399val"),
        "type": "user",
        "user": username,
        "_": str(int(time.time() * 1000)),
    })
    response = session.get(f"{WEB_VALIDATE_USER_API}&{query}")
    try:
        data = _parse_jsonp(response.body)
    except RemoteParseError:
        excerpt = _page_excerpt(response.body, limit=60) or "校验响应无法解析"
        return False, excerpt, response
    msg = str(data.get("msg") or "").strip()
    return bool(data.get("state")), msg, response


def _web_step(
    response: "_http.HttpResponse",
    bundle: RegistrationBundle,
    login_cookies: tuple[str, ...],
) -> tuple[SubmitKind, bool, str, bool]:
    """解析一次 web 注册响应。

    先去掉响应里可能回显的 PII 再解析 JSONP；解析失败时返回
    ``kind="unknown"`` 并提示注册请求已发出、结果未知（附页面摘要）。

    Returns:
        ``(kind, ok, message, needs_image_captcha)``。
        ``needs_image_captcha`` 仅在「未成功 + 响应 ``code=200``」时为 True，
        表示需要用图形验证码重提交（``code=360`` 是手机验证码，不在此列）。
    """
    body = _redact_text(response.body, bundle)
    try:
        data = _parse_jsonp(body)
    except RemoteParseError:
        excerpt = _page_excerpt(body)
        message = (
            "web 提交响应无法解析（注册请求已发送，结果未知），"
            "请登录 https://u.4399.com/ 确认"
        )
        if excerpt:
            message += f"；页面摘要：{excerpt}"
        return "unknown", False, message, False

    kind, ok, message = _classify_web_response(
        payload=data,
        status=response.status,
        body=body,
        request_url=WEB_REG_API,
        final_url=response.url,
        login_cookies=login_cookies,
    )
    needs_captcha = (not ok) and data.get("code") == 200
    return kind, ok, message, needs_captcha


def _fetch_web_captcha(session: "_http.RemoteSession") -> bytes:
    """拉一张 web 图形验证码图片（150×45，PNG 原始字节，绑定当前会话的 WEBSESSION）。

    URL 上带毫秒时间戳 ``_`` 防缓存；优先用 ``response.raw``，没有才退回
    ``response.body`` 的 UTF-8 编码；空数据会抛 :class:`RemoteParseError`。
    """
    url = f"{WEB_CAPTCHA_API}&_={int(time.time() * 1000)}"
    response = session.get(url)
    image = response.raw or response.body.encode("utf-8", errors="replace")
    if not image:
        raise RemoteParseError("验证码接口没有返回图片数据")
    return image


def _verify_web_captcha(
    session: "_http.RemoteSession", code: str
) -> tuple[bool, str]:
    """用 GET ``verifyCode``（JSONP）校验图形验证码。

    响应 ``state`` 为真即通过；否则返回服务端的 ``msg``（没有就退回
    「验证码错误」），响应不是合法 JSONP 时返回页面摘要。

    Returns:
        ``(passed, reason)``；``reason`` 仅在未通过时有意义，通过时为空串。
    """
    query = urllib.parse.urlencode({
        "jsoncallback": jsonp_callback("gen4399vc"),
        "code": code,
        "_": str(int(time.time() * 1000)),
    })
    response = session.get(f"{WEB_VERIFY_CODE_API}&{query}")
    body = response.body.strip()
    try:
        data = _parse_jsonp(body)
    except RemoteParseError:
        return False, _page_excerpt(body, limit=60) or "校验响应无法解析"
    if data.get("state"):
        return True, ""
    message = str(data.get("msg") or "").strip()
    return False, message or "验证码错误"


def _solve_web_captcha(
    session: "_http.RemoteSession", solver: CaptchaSolver
) -> tuple[bytes, str]:
    """拉图 → 调用识别回调 → 返回 ``(图片字节, 去掉首尾空白的验证码)``。"""
    image = _fetch_web_captcha(session)
    raw_code = solver(image)
    return image, str(raw_code or "").strip()


def submit_web(
    bundle: RegistrationBundle,
    *,
    timeout: float,
    retry_policy: RetryPolicy | None,
    started: float,
    on_response: ResponseHook | None = None,
    captcha: CaptchaSolver | None = None,
    captcha_attempts: int = 3,
    verify: bool = True,
    transport: "TransportOptions | None" = None,
) -> SubmitResult:
    """web 路径：校验用户名 → checkUser 取 key → DES 加密密码 → GET /user/?_c=reg。

    先加载注册页并调用浏览器同款的 ``_c=reg&_a=checkUser&type=user`` 用户名校验，
    再取 encryptCode 并用 GET（JSONP）提交注册。

    服务端返回 ``code=200``（风控要求图形验证码）时，若提供了 ``captcha``
    回调，则走「拉图 → 识别 → verifyCode 校验 → 重新取 encryptCode 并重新加密
    → 带 ``chk_code`` 重提交」，最多 ``captcha_attempts`` 轮（默认 3）。每轮
    校验结果都会回告给带 ``feedback`` 的识别器（自学习字库据此积累样本）。

    Args:
        bundle: 待提交的 :class:`~gen4399.registration.RegistrationBundle`。
        timeout: 单次请求超时（秒）；仅在没有 ``transport`` 时用于新建会话。
        retry_policy: 只作用于 GET；注册请求不重试。
        started: 调用方记录的 ``time.monotonic()`` 起点，用于填 ``elapsed``。
        on_response: 注册 GET 响应回调（每次注册请求后调用一次，含验证码重提交）。
        captcha: 图形验证码识别回调；不传则返回 ``kind="captcha"``。
        captcha_attempts: 验证码最多重试轮数（含重新取图）。
        verify: 成功后是否复核账号（GET ``https://u.4399.com/``）。
        transport: 可选传输选项；不给则新建 :class:`RemoteSession`。

    Returns:
        :class:`~gen4399._submit_types.SubmitResult`；``captcha`` 轮数记在
        ``captcha_attempts`` 字段里。``code=360``（手机验证码）不会重试，直接
        按 ``kind="captcha"`` 返回。
    """
    session = (
        transport.new_session()
        if transport is not None
        else _http.RemoteSession(timeout=timeout, policy=retry_policy)
    )
    # web 流程全程用注册页做 Referer（对齐浏览器行为；后续请求也沿用）
    session.referer = WEB_REG_PAGE_URL
    # 浏览器先加载注册页，再在输入用户名时调用 validateUser
    try:
        session.get(WEB_REG_PAGE_URL)
    except RemoteError:
        pass
    valid, validate_message, validate_response = _web_validate_username(
        session, bundle.username
    )
    if not valid:
        return _final_result(
            bundle,
            kind="rejected",
            ok=False,
            message=f"用户名校验未通过（{validate_message or '服务端拒绝'}）",
            app_id="",
            endpoint=WEB_VALIDATE_USER_API,
            response=validate_response,
            encrypted=(),
            field_names=(),
            login_cookies=present_login_cookies(session),
            captcha_attempts=0,
            verified=None,
            started=started,
            proxy=mask_proxy(getattr(session, "proxy", None)),
        )
    encrypt_code = _web_encrypt_code(session, bundle.username)
    payload, encrypted = _build_web_payload(bundle, encrypt_code)
    field_names = tuple(payload)

    def login_cookies_since(before: set[str]) -> tuple[str, ...]:
        after = set(session.cookies)
        return tuple(
            name
            for name in _LOGIN_COOKIE_NAMES
            if name in after and name not in before
        )

    before = set(session.cookies)
    response = _web_get_reg(session, payload, on_response)
    kind, ok, message, needs_captcha = _web_step(
        response, bundle, login_cookies_since(before)
    )

    rounds = 0
    if needs_captcha and captcha is None:
        message = (
            "服务端要求图形验证码（code=200）：请通过 captcha= 传入识别回调"
            "（人工输入或外部 OCR）后重试"
        )
    while needs_captcha and captcha is not None and rounds < captcha_attempts:
        rounds += 1
        image, code = _solve_web_captcha(session, captcha)
        if not code:
            continue
        passed, reason = _verify_web_captcha(session, code)
        _common.notify_captcha_feedback(captcha, image, code, passed)
        if not passed:
            message = f"验证码未通过（{reason}），已重新取图重试"
            continue
        before = set(session.cookies)
        # 浏览器验证码通过后会重新走 submitForm：重新取 encryptCode、重新加密
        encrypt_code = _web_encrypt_code(session, bundle.username)
        payload, encrypted = _build_web_payload(bundle, encrypt_code)
        field_names = tuple(payload)
        retry_payload = dict(payload)
        retry_payload["chk_code"] = code
        response = _web_get_reg(session, retry_payload, on_response)
        kind, ok, message, needs_captcha = _web_step(
            response, bundle, login_cookies_since(before)
        )
        if ok:
            message = f"web 注册成功（第 {rounds} 轮验证码后通过；{message}）"

    if not ok and needs_captcha:
        kind = "captcha"
        if rounds:
            message = (
                f"图形验证码 {rounds} 轮仍未通过（最后提示：{message}）；"
                "web 的验证码是 150×45，它的识别要用 --captcha-learn"
                "（自学习字库，实测字符准确率约 80%）或 --captcha-prompt "
                "--captcha-zoom 8 人工输入；unified 路径的 60×30 才走 --captcha-matcher"
            )

    verified = (
        _common.verify_account(session, bundle.username) if (ok and verify) else None
    )
    return _final_result(
        bundle,
        kind=kind,
        ok=ok,
        message=message,
        app_id="",
        endpoint=WEB_REG_API,
        response=response,
        encrypted=encrypted,
        field_names=field_names,
        login_cookies=present_login_cookies(session),
        captcha_attempts=rounds,
        verified=verified,
        started=started,
        proxy=mask_proxy(getattr(session, "proxy", None)),
    )


def _web_encrypt_code(
    session: "_http.RemoteSession", username: str
) -> str:
    """调 ``checkUser``（GET，JSONP）取 web 路径的密码加密 key（encryptCode）。

    响应的 ``data`` 字段就是 encryptCode；解析失败或字段为空/非字符串时抛
    :class:`RemoteParseError`（接口结构可能已变化）。
    """
    query = urllib.parse.urlencode({
        "user": username,
        "jsoncallback": jsonp_callback("gen4399cu"),
        "_": str(int(time.time() * 1000)),
    })
    response = session.get(f"{WEB_CHECK_USER_API}&{query}")
    try:
        payload = _parse_jsonp(response.body)
    except RemoteParseError as exc:
        raise RemoteParseError(f"checkUser 响应无法解析：{exc}") from exc
    code = payload.get("data")
    if not isinstance(code, str) or not code:
        raise RemoteParseError(
            "checkUser 未返回 encryptCode，接口结构可能已变化"
        )
    return code


def _build_web_payload(
    bundle: RegistrationBundle, encrypt_code: str
) -> tuple[dict[str, str], tuple[str, ...]]:
    """组装 web 路径提交字段（密码用页面同款 ``encode_4399`` 加密）。

    ``login_password`` 与 ``relogin_pwd`` 都是 ``encode_4399(password, encrypt_code)``
    的密文（与浏览器提交一致），其余是 ``cid=3000``、``login_name``、``qq``、
    实名 ``true_name`` / ``sfz`` 和 ``encrypt=1``。注意这里的「加密字段」是
    DES（``_WEB_ENCRYPTED_FIELDS``），不是 unified 的 AES。

    Returns:
        ``(payload, encrypted_fields)``。
    """
    payload = {
        "cid": "3000",
        "login_name": bundle.username,
        "login_password": encode_4399(bundle.password, encrypt_code),
        "relogin_pwd": encode_4399(bundle.password, encrypt_code),
        "qq": bundle.qq or "",
        "true_name": bundle.realname,
        "sfz": bundle.idcard,
        "encrypt": "1",
    }
    return payload, _WEB_ENCRYPTED_FIELDS
