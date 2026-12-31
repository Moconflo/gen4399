"""unified 路径（``ptlogin.4399.com``，AES 加密 + 表单页）。

流程：GET ``regFrame.do`` 拿注册表单的隐藏域与会话 → 用
:func:`gen4399.submit._build_payload` 组装字段（剔除 ``UNIFIED_DROP_FIELDS``，
``sec=1`` 时 AES 加密敏感字段）→ POST ``register.do``。

服务端在风控下会改渲染带图形验证码的表单（``inputCaptcha`` +
``captcha.do?captchaId=…``）：此时若提供了 ``captcha`` 回调，就取图识别后带
验证码重提交，最多 ``captcha_attempts`` 轮（默认 3）。本路径提交的验证码是
60×30 的小图，可用 :func:`gen4399.captcha.matcher_captcha_solver` 识别。

POST 只发一次、不自动重试。浏览器提交 regFrame 里的表单时会带 Referer /
Origin / Sec-Fetch-*；缺这些头时服务端会回 202 限流，因此本模块会补齐
（见 :func:`submit_unified` 里的注释）。
"""

from __future__ import annotations

import re
import time
import urllib.parse

from .._captcha import CaptchaSolver
from ._common import _LOGIN_COOKIE_NAMES, present_login_cookies
from .._submit_classify import _classify_response
from .._submit_types import (
    SubmitResult,
    _final_result,
    _redact_text,
    _safe_url,
    mask_proxy,
)
from ..registration import RegistrationBundle
from ..transport import TransportOptions
from ..remote import RemoteParseError, RetryPolicy, _http
from . import (
    UNIFIED_CAPTCHA_API,
    UNIFIED_DROP_FIELDS,
    ResponseHook,
)
from . import _common

__all__ = ["submit_unified"]

_CAPTCHA_ID_RE = re.compile(r"captchaId=([A-Za-z0-9]+)")


def submit_unified(
    bundle: RegistrationBundle,
    *,
    app_id: str,
    level: int,
    timeout: float,
    retry_policy: RetryPolicy | None,
    started: float,
    on_response: ResponseHook | None = None,
    captcha: CaptchaSolver | None = None,
    captcha_attempts: int = 3,
    verify: bool = True,
    transport: "TransportOptions | None" = None,
) -> SubmitResult:
    """unified 路径：regFrame.do -> AES 加密 -> POST register.do。

    服务端在风控判定下会改渲染带图形验证码的表单（``inputCaptcha`` +
    ``captcha.do?captchaId=…``），此时若提供了 ``captcha`` 回调，就取图识别后
    带验证码重提交，最多 ``captcha_attempts`` 轮（默认 3）。验证码字段名以
    响应页为准：有 ``inputCaptcha`` 就发它，否则发 ``fCaptcha``。

    Args:
        bundle: 待提交的 :class:`~gen4399.registration.RegistrationBundle`。
        app_id: 业务方 appId（同时用于 ``regFrame.do`` 与 ``register.do``）。
        level: 注册等级。
        timeout: 单次请求超时（秒）；仅在没有 ``transport`` 时用于新建会话。
        retry_policy: 只作用于 GET；注册 POST 不重试。
        started: 调用方记录的 ``time.monotonic()`` 起点，用于填 ``elapsed``。
        on_response: 注册 POST 响应回调（每次 POST 后调用一次，含验证码重提交）。
        captcha: 图形验证码识别回调；不传则遇验证码时返回 ``kind="captcha"``。
        captcha_attempts: 验证码最多重试轮数（含重新取图）。
        verify: 成功后是否复核账号（GET ``https://u.4399.com/``）。
        transport: 可选传输选项；不给则新建 :class:`RemoteSession`。

    Returns:
        :class:`~gen4399._submit_types.SubmitResult`。
    """
    # 延迟导入：``UNIFIED_SEND_REALNAME`` 是模块级开关，运行期改了要立刻生效
    from . import _build_payload

    session = (
        transport.new_session()
        if transport is not None
        else _http.RemoteSession(timeout=timeout, policy=retry_policy)
    )
    form_url = _form_url(app_id, level)
    form_page = session.get(form_url)
    form = _http.parse_registration_form(form_page.body)
    action = form.action or _http.REGISTER_URL
    # 浏览器提交 regFrame 里的表单时，Referer 是 regFrame 自身、并带 Origin /
    # Sec-Fetch-*。缺少这些头时服务端会返回 202 + 「请稍后再试~」
    # （实测 2026-11-08：补齐后同一套字段直接建号成功；历史实测，非永久保证）。
    session.referer = form_url
    session.extra_headers = {
        "Origin": "https://ptlogin.4399.com",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "iframe",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-User": "?1",
    }

    payload, encrypted = _build_payload(bundle, form, app_id, level)
    field_names = tuple(payload)

    def _post(
        data: dict[str, str],
    ) -> tuple["_http.HttpResponse", tuple[str, ...]]:
        before = set(session.cookies)
        resp = session.post(action, data)
        if on_response is not None:
            on_response(resp)
        new_login = tuple(
            name
            for name in _LOGIN_COOKIE_NAMES
            if name in session.cookies and name not in before
        )  # 与 present_login_cookies 的区别：只看本次 POST 新增的登录 Cookie
        return resp, new_login

    def _classify(resp, new_login):
        return _classify_response(
            status=resp.status,
            body=_redact_text(resp.body, bundle),
            request_url=action,
            final_url=resp.url,
            login_cookies=new_login,
        )

    response, login_cookies = _post(payload)
    kind, ok, message = _classify(response, login_cookies)

    rounds = 0
    while not ok and captcha is not None and rounds < captcha_attempts:
        captcha_id = _unified_captcha_id(response.body)
        if not captcha_id:
            break
        rounds += 1
        image = _fetch_unified_captcha(session, captcha_id)
        code = str(captcha(image) or "").strip()
        if not code:
            continue
        retry_payload = _captcha_retry_payload(payload, response.body, code)
        response, login_cookies = _post(retry_payload)
        kind, ok, message = _classify(response, login_cookies)
        if ok:
            message = f"注册成功（第 {rounds} 轮图形验证码后通过；{message}）"

    if not ok and _unified_captcha_id(response.body):
        kind = "captcha"
        if captcha is None:
            message = (
                "服务端要求图形验证码（inputCaptcha）：请通过 captcha= 传入识别"
                f"回调后重试；服务端提示：{message}"
            )
        elif rounds:
            message = (
                f"图形验证码 {rounds} 轮仍未通过（最后提示：{message}）；"
                "若一直失败，可能是识别模板已过期，可改用 captcha="
                "prompt_captcha_solver() 人工输入，或用 --captcha-cmd 接外部 OCR"
            )

    verified = _common.verify_account(session, bundle.username) if (ok and verify) else None
    return _final_result(
        bundle,
        kind=kind,
        ok=ok,
        message=message,
        app_id=app_id,
        endpoint=_safe_url(action) or "",
        response=response,
        encrypted=encrypted,
        field_names=field_names,
        login_cookies=present_login_cookies(session),
        captcha_attempts=rounds,
        verified=verified,
        started=started,
        proxy=mask_proxy(getattr(session, "proxy", None)),
    )


def _unified_captcha_id(body: str) -> str:
    """从服务端重渲染的注册表单里取图形验证码的 ``captchaId``。

    页面里既没有 ``fCaptcha`` 也没有 ``inputCaptcha`` 时返回空串；有其中之一
    但匹配不到 ``captchaId=…`` 时也返回空串（调用方据此停止验证码重试）。
    """
    if "fCaptcha" not in body and "inputCaptcha" not in body:
        return ""
    match = _CAPTCHA_ID_RE.search(body)
    return match.group(1) if match else ""


def _fetch_unified_captcha(
    session: "_http.RemoteSession", captcha_id: str
) -> bytes:
    """拉一张 unified 图形验证码（JPEG/PNG 原始字节，绑定当前会话的 USESSIONID）。

    优先用 ``response.raw``（二进制原样返回），没有才退回 ``response.body`` 的
    UTF-8 编码；空数据会抛 :class:`RemoteParseError`。
    """
    url = f"{UNIFIED_CAPTCHA_API}?captchaId={urllib.parse.quote(captcha_id)}"
    response = session.get(url)
    image = response.raw or response.body.encode("utf-8", errors="replace")
    if not image:
        raise RemoteParseError("验证码接口没有返回图片数据")
    return image


def _captcha_field_name(body: str) -> str:
    """服务端重渲染的验证码页里，验证码输入框的字段名。

    实测 2026-11-08：用户名注册的验证码页同时有 ``inputCaptcha``（可见输入框）
    和 ``fCaptcha``（手机验证码弹窗模板里的输入框），**服务端校验的是前者**；
    只发 ``fCaptcha`` 会一直得到「验证码错误」。
    """
    if 'name="inputCaptcha"' in body or "name='inputCaptcha'" in body:
        return "inputCaptcha"
    return "fCaptcha"


def _captcha_retry_payload(
    payload: dict[str, str], body: str, code: str
) -> dict[str, str]:
    """带验证码的重提交字段：优先用响应页表单的新隐藏域做基线。

    响应页能解析出表单隐藏域时，以它为基线（同样剔除
    :data:`gen4399.submit.UNIFIED_DROP_FIELDS`，并补回原 payload 里的
    ``username`` / ``password`` / ``passwordveri``；页面新下发的 ``sessionId``
    等字段据此更新），否则沿用原 payload。最后把验证码写进
    :func:`_captcha_field_name` 决定的字段（``inputCaptcha`` 优先，其次
    ``fCaptcha``）。
    """
    retry = dict(payload)
    try:
        form = _http.parse_registration_form(body)
    except Exception:  # pragma: no cover - 解析失败就退回原 payload
        form = None
    if form is not None and form.hidden:
        base = {
            name: value
            for name, value in form.hidden.items()
            if name not in UNIFIED_DROP_FIELDS
        }
        for name in ("username", "password", "passwordveri"):
            if name in payload:
                base[name] = payload[name]
        retry = base
    retry[_captcha_field_name(body)] = code
    return retry


def _form_url(app_id: str, level: int) -> str:
    """构造注册面板 GET 地址（``regFrame.do``，参数与服务端页面一致）。

    参数里 ``v`` 是毫秒时间戳（防缓存），其余大多是固定值；只有 ``appId`` /
    ``level`` 来自调用方。
    """
    params = {
        "regMode": "reg_normal",
        "postLoginHandler": "refreshParent",
        "displayMode": "",
        "bizId": "",
        "redirectUrl": "",
        "css": "",
        "appId": app_id,
        "gameId": "",
        "noEmail": "false",
        "regIdcard": "true",
        "autoLogin": "false",
        "cid": "",
        "aid": "",
        "ref": "",
        "level": str(level),
        "mainDivId": "popup_reg_div",
        "includeFcmInfo": "false",
        "externalLogin": "qq",
        "fcmFakeValidate": "false",
        "expandFcmInput": "false",
        "userNameLabel": "",
        "userNameTip": "",
        "welcomeTip": "",
        "v": str(int(time.time() * 1000)),
    }
    return f"{_http.REG_FRAME_URL}?{urllib.parse.urlencode(params)}"
