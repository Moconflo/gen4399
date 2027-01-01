"""注册提交：把准备好的 :class:`RegistrationBundle` 真正提交到 4399。

两条注册路径（由 ``bundle.path`` 决定，取值 ``web`` / ``unified``）::

    unified（ptlogin.4399.com）
      GET  /ptlogin/regFrame.do         # 拿表单隐藏域 + 会话 Cookie（USESSIONID）
      POST /ptlogin/register.do         # 回传隐藏域（剔除 UNIFIED_DROP_FIELDS）
        ├─ sec=1 时 AES 加密 password/passwordveri/realname/idcard
        ├─ 默认连同 realname/idcard 一起提交（UNIFIED_SEND_REALNAME = True）
        └─ 成功页含 isAutoRegSuccess(true) 与 Pauth/Uauth/Xauth 等 Cookie
      服务端改渲染带图形验证码的表单（inputCaptcha / captcha.do?captchaId=…）时：
      GET  /ptlogin/captcha.do?captchaId=…   # 60×30 验证码图片（绑定当前会话）
      POST /ptlogin/register.do + inputCaptcha   # 带验证码重提交，最多 captcha_attempts 轮

    web（web.4399.com 用户中心）
      GET  /user/reg.php                  # 注册页（浏览器先加载）
      GET  /user/?_c=reg&_a=checkUser     # 提交前用户名校验（type=user）
      GET  /user/?_c=login&_a=checkUser   # 取 encryptCode（encryptCode 在响应的 data 里）
      GET  /user/?_c=reg&jsoncallback=?   # DES 加密密码 + JSONP 响应（表单字段走 query）
        └─ 解析 {state, code, msg, validateState}
      code=200（风控要图形验证码）时：
        GET  /util/?_c=code&t=reg         # 150×45 验证码图片（绑定 WEBSESSION）
        GET  /user/?_c=reg&_a=verifyCode  # 校验验证码 → {state:true}
        重新取 encryptCode/重新加密后
        GET  /user/?_c=reg&jsoncallback=?&chk_code=…  # 带验证码重提交，最多 captcha_attempts 轮

本库不会自己发起提交：必须由调用方显式调用 :func:`submit_registration`；
该函数**调用即提交**，没有预演模式。命令行 ``submit`` / ``batch``
同样调用即提交。

提交行为要点：

* 两条路径的注册请求 **都永不自动重试**（``retry_policy`` 只作用于 GET）。
  额外发出的注册请求只有两种：图形验证码重提交（见下条；web 为 GET，unified
  为 POST），以及 ``kind="throttled"``（服务端限流）时由
  :func:`submit_registration` 按 ``throttle_retries``（默认 1 次）做的退避重试。
* **两条路径都支持图形验证码**（不是只有 web）：``captcha`` 回调返回文本后
  带验证码重提交，最多 ``captcha_attempts`` 轮（默认 3 轮）。
* 成功后默认复核账号（``verify=True``）：带同一会话 GET
  ``https://u.4399.com/``，页面里出现用户名即认为账号已生效。
* 结果 ``kind`` 取值见 :data:`SubmitKind`：``success`` / ``rejected`` /
  ``captcha`` / ``throttled`` / ``unknown``。

安全与合规：

* 请仅使用本人的真实身份信息，并自行确认符合 4399 用户协议；
  不要批量注册他人账号。
* 图形验证码的 ``captcha`` 回调由调用方提供；本库自带现成实现
  （人工输入 / 外部 OCR / 60×30 模板 matcher / web 150×45 自学习字库），
  但识别不保证成功，必要时仍需人工输入或接入别的识别方式。
* unified 路径默认**会提交实名信息**：:data:`UNIFIED_SEND_REALNAME` 为
  ``True``，``realname``/``idcard`` 会随表单一起回传；把它改成 ``False``
  就只提交用户名/密码。无论开关如何，:data:`UNIFIED_DROP_FIELDS` 里的
  字段都必须剔除，见该常量的说明。
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable

from .._aes import encrypt_aes
from .._captcha import CaptchaSolver as CaptchaSolverType
from ..registration import RegistrationBundle
from ..remote import (
    DEFAULT_APP_ID,
    DEFAULT_TIMEOUT,
    RetryPolicy,
)
from ..transport import TransportOptions
from ..remote import _http

from .._submit_types import (  # noqa: F401 - 部分名字仅用于对外再导出
    SubmitError,
    SubmitKind,
    SubmitResult,
    _extract_error_message,
    _final_result,
    _page_excerpt,
    _redact_text,
    _safe_url,
    mask_proxy,
)
from .._submit_classify import (  # noqa: F401 - 部分名字仅用于对外再导出
    _INFO_PAGE_RE,
    _SUCCESS_RE,
    _THROTTLE_RE,
    _classify_response,
    _classify_web_response,
    _parse_jsonp,
)



__all__ = [
    "CaptchaSolver",
    "UNIFIED_DROP_FIELDS",
    "UNIFIED_SEND_REALNAME",
    "SubmitKind",
    "ResponseHook",
    "SubmitError",
    "SubmitResult",
    "submit_registration",
]

#: ``SubmitResult.kind`` 的合法取值（``SubmitKind`` 定义在 :mod:`._submit_types`，此处再导出）

#: 注册请求响应回调（诊断用；收到原始 ``HttpResponse``，不改变提交行为；
#: 回调抛出的异常会向上传播，此时请求已经发出）
ResponseHook = Callable[["_http.HttpResponse"], None]

#: 图形验证码识别回调（唯一定义在 :mod:`gen4399._captcha`：
#: 入参是验证码图片原始字节，返回识别出的文本）。
CaptchaSolver = CaptchaSolverType

#: ``sec=1`` 时需要加密（AES）的字段
ENCRYPTED_FIELDS = ("password", "passwordveri", "realname", "idcard")

#: unified 路径要从服务端隐藏域里**剔除**的字段。
#:
#: 实测（2026-11-08）：``regFrame.do`` 页面里的这些隐藏域一旦原样回传，
#: ``POST /ptlogin/register.do`` 会返回空白「4399提示」页（``info_page``
#: 外壳：没有 ``#Msg``、不下发任何登录 Cookie），注册不会发生；剔除后
#: 同一套数据可以正常建号（成功页含 ``isAutoRegSuccess(...true)`` 与
#: ``Pauth``/``Uauth``/``Xauth`` 等 Cookie）。
#:
#: 这些字段分两类：
#:
#: * 布局/防沉迷/前端校验开关（弹窗容器 id、跨域 iframe、是否展示注册信息、
#:   实名前端校验开关等）——服务端有默认值，不需要回传；
#: * 协议/前端开关字段（``reg_eula_agree`` / ``autoLogin`` / ``fCaptcha`` 等）——
#:   一并回传时服务端会改走空白提示页。
#:
#: 注意这个集合里**没有** ``realname`` / ``idcard``：按 :data:`UNIFIED_SEND_REALNAME`
#: 的说明，剔除上面这些协议/开关字段之后，这两个字段可以正常提交
#: （用假身份时服务端可能进入实名/风控分支，返回同一张空白提示页）。
UNIFIED_DROP_FIELDS = frozenset({
    "crossDomainUrl",
    "mainDivId",
    "showRegInfo",
    "includeFcmInfo",
    "expandFcmInput",
    "fcmFakeValidate",
    "realnameValidate",
    "userNameLabel",
    "iframeId",
    "email",
    "reg_eula_agree",
    "autoLogin",
    "fCaptcha",
})

#: unified 路径是否把实名信息（``realname`` / ``idcard``）一起提交。
#:
#: 默认 ``True``：实测（2026-11-08）在剔除 :data:`UNIFIED_DROP_FIELDS` 之后，
#: 表单隐藏域 + ``realname``/``idcard``（AES 密文）可以正常建号。注意**必须
#: 连带剔除** :data:`UNIFIED_DROP_FIELDS` 里的 ``reg_eula_agree`` / ``autoLogin``
#: / ``fCaptcha``——这三个一起回传时服务端会改走空白「4399提示」页。
#:
#: 想要「不实名」的账号可以改成 ``False``（只提交用户名/密码，并在
#: :func:`_build_payload` 里显式去掉表单隐藏域原有的空 ``realname``/``idcard``）。
#: 这是模块级全局，运行期改 :mod:`gen4399.config` 的开关也会作用于下一次提交。
UNIFIED_SEND_REALNAME = True

#: 登录成功后 4399 会下发的 Cookie 名（只看名字，不看值；定义在
#: :mod:`._common`，与 :mod:`gen4399.login` 里的同名常量一致）
from ._common import _LOGIN_COOKIE_NAMES  # noqa: E402,F401

#: web 路径注册页
WEB_REG_PAGE_URL = "https://web.4399.com/user/reg.php"

#: web 路径注册提交接口（GET，响应是 JSONP ``callback({...})``）
WEB_REG_API = "https://web.4399.com/user/?_c=reg"

#: web 路径提交前的用户名前置校验（浏览器的 ``validateUser`` 调用）
WEB_VALIDATE_USER_API = "https://web.4399.com/user/?_c=reg&_a=checkUser"

#: web 路径取密码加密 key 的接口
WEB_CHECK_USER_API = "https://web.4399.com/user/?_c=login&_a=checkUser"

#: unified 路径图形验证码图片（绑定当前会话的 ``USESSIONID`` / 页面 captchaId）
UNIFIED_CAPTCHA_API = "https://ptlogin.4399.com/ptlogin/captcha.do"

#: web 路径图形验证码图片（绑定当前会话的 ``WEBSESSION`` Cookie）
WEB_CAPTCHA_API = "https://web.4399.com/util/?_c=code&t=reg"

#: web 路径校验图形验证码（JSONP，``state=true`` 表示通过）
WEB_VERIFY_CODE_API = "https://web.4399.com/user/?_c=reg&_a=verifyCode"

#: web 路径需要 DES 加密的字段
_WEB_ENCRYPTED_FIELDS = ("login_password", "relogin_pwd")

#: JSONP 响应 ``callback({...})``、失败信息 ``<div id="Msg">``、成功标记
#: ``isAutoRegSuccess=true``、限流文案与「提示」页外壳（``body id="info_page"``）
#: 的匹配规则都定义在 :mod:`gen4399._submit_classify`（``_SUCCESS_RE`` /
#: ``_THROTTLE_RE`` / ``_INFO_PAGE_RE`` 等在此再导出供旧代码引用）。

#: 服务端重渲染表单里的图形验证码 id（``captcha.do?captchaId=…``）
_CAPTCHA_ID_RE = re.compile(r"captchaId=([A-Za-z0-9]+)")

#: 注册成功后复核账号用的页面（同一会话带 Pauth 等 Cookie 访问）
VERIFY_URL = "https://u.4399.com/"




from ._common import (  # noqa: F401 - 旧名字兼容
    jsonp_callback as _jsonp_callback,  # noqa: F401
    present_login_cookies as _present_login_cookies,  # noqa: F401
    validate_args as _validate_args,  # noqa: F401
    verify_account as _verify_account,  # noqa: F401
)
from .unified import submit_unified
from .web import submit_web

#: 兼容旧名字（2.x 里是 ``gen4399.submit._submit_web``）
_submit_web = submit_web
_submit_unified = submit_unified


def _build_payload(
    bundle: RegistrationBundle,
    form: "_http.RegFormSnapshot",
    app_id: str,
    level: int,
) -> tuple[dict[str, str], tuple[str, ...]]:
    """以服务端表单隐藏域为基线，组装最终 POST 字段（不联网）。

    会剔除 :data:`UNIFIED_DROP_FIELDS`（实测回传这些隐藏域会让服务端改走
    空白「4399提示」页），再写入 ``username`` / ``password`` / ``passwordveri``
    / ``appId`` / ``level`` / ``sec``，缺 ``regMode`` 时补 ``reg_normal``。

    实名信息只在 :data:`UNIFIED_SEND_REALNAME` 为真时才带（**默认就是真**，即
    默认带 ``realname``/``idcard``，见该常量的说明）；为假时显式删掉表单隐藏域
    里原有的空 ``realname``/``idcard``。

    ``sec`` 缺失时按 ``"1"`` 处理（与实测页面一致，宁可加密也不明文发送）。

    Returns:
        ``(payload, encrypted_fields)``；``encrypted_fields`` 是本次实际做了
        AES 加密的字段名（``sec != "1"`` 时为空元组）。
    """
    payload = {
        name: value
        for name, value in form.hidden.items()
        if name not in UNIFIED_DROP_FIELDS
    }
    payload.update({
        "username": bundle.username,
        "password": bundle.password,
        "passwordveri": bundle.password,
    })
    if UNIFIED_SEND_REALNAME:
        payload["realname"] = bundle.realname
        payload["idcard"] = bundle.idcard
    else:
        # 表单隐藏域里本来就有空的 realname/idcard，关掉开关时要显式去掉
        payload.pop("realname", None)
        payload.pop("idcard", None)
    payload["appId"] = app_id
    payload["level"] = str(level)
    payload.setdefault("regMode", "reg_normal")

    sec = (form.sec or payload.get("sec") or "1").strip()
    payload["sec"] = sec
    encrypted: tuple[str, ...] = ()
    if sec == "1":
        names = tuple(name for name in ENCRYPTED_FIELDS if name in payload)
        for name in names:
            payload[name] = encrypt_aes(payload[name])
        encrypted = names
    return payload, encrypted


def submit_registration(
    bundle: RegistrationBundle,
    *,
    app_id: str = DEFAULT_APP_ID,
    level: int = 4,
    timeout: float = DEFAULT_TIMEOUT,
    retry_policy: RetryPolicy | None = None,
    on_response: ResponseHook | None = None,
    captcha: CaptchaSolver | None = None,
    captcha_attempts: int = 3,
    verify: bool = True,
    transport: "TransportOptions | None" = None,
    throttle_retries: int = 1,
    throttle_backoff: float = 20.0,
) -> SubmitResult:
    """把准备好的注册数据真正提交到 4399（支持 ``web`` / ``unified``）。

    ==========  =====================================================
    ``web``     ``GET user/reg.php`` → ``GET user/?_c=reg&_a=checkUser``
                校验用户名 → ``GET user/?_c=login&_a=checkUser`` 取
                encryptCode → ``encode_4399``（DES）加密密码 →
                ``GET user/?_c=reg``（JSONP 响应，按 ``state/code/msg`` 判定）；
                返回 ``code=200`` 时用 ``captcha`` 识别图形验证码、先调
                ``verifyCode`` 校验，通过后重新取 encryptCode/重新加密，再带
                ``chk_code`` 重提交
    ``unified`` ``GET regFrame.do`` 取隐藏域/会话 → 剔除
                :data:`UNIFIED_DROP_FIELDS` → ``sec=1`` 时 AES 加密敏感
                字段 → ``POST register.do``；服务端改渲染带验证码的表单
                （``inputCaptcha``）时取 ``captcha.do`` 识别后带验证码
                重提交
    ==========  =====================================================

    注册请求本身不自动重试（``retry_policy`` 只作用于 GET，web 注册 GET 使用
    ``get_once`` 单次发送）。除验证码重提交（最多 ``captcha_attempts`` 轮）外，
    唯一额外的注册请求是限流退避重试（``throttle_retries`` 默认 1 次，按
    ``throttle_backoff`` 的 2 倍递增等待）。

    Args:
        bundle: :func:`gen4399.prepare_registration` 的返回值（``path`` 为
            ``web`` 或 ``unified``）。
        app_id: 业务方 appId，默认 ``u4399``（**仅 unified 使用**）。
        level: 注册等级，默认 4（**仅 unified 使用**）。
        timeout: 单次请求超时（秒）。
        retry_policy: 只作用于 GET；注册请求永远单次尝试。
        on_response: 可选的注册请求响应回调（``HttpResponse``），用于诊断；
            不改变提交/判定行为。回调抛出的异常会向上传播（此时请求已发出）。
        captcha: 图形验证码识别回调（入参验证码图片原始字节，返回识别文本）。
            **两条路径都会调用**：web 在服务端返回 ``code=200`` 时用，
            unified 在服务端重渲染带 ``inputCaptcha`` 的表单时用；不传则停在
            ``kind="captcha"``。本库自带若干现成实现（人工/外部 OCR/内置
            60×30 matcher/web 自学习字库），但识别不保证成功，识别失败时
            仍需人工输入或换别的识别方式。
        captcha_attempts: 验证码最多重试轮数（含重新取图），默认 3，必须 >= 1。
        verify: 成功后是否复核账号，默认 ``True``：带同一会话 GET
            ``https://u.4399.com/``，页面里出现用户名即认为账号已生效；
            复核结果放在 :attr:`SubmitResult.verified`（``None`` 表示无法判断）。
        throttle_retries: 遇到 `kind="throttled"`（服务端限流）时额外重试几次，
            默认 1。这类响应**确定没有建号**，重试是安全的；传 0 关闭自动退避。
        throttle_backoff: 首次退避秒数，之后按 2 倍递增（默认 20 秒）。
        transport: 可选的 :class:`~gen4399.transport.TransportOptions`（代理 /
            随机 UA）。不给则内部新建 :class:`~gen4399.remote._http.RemoteSession`。

    Returns:
        :class:`SubmitResult`；``.kind == "success"`` 表示（可判定为）成功，
        ``kind`` 取 ``success`` / ``rejected`` / ``captcha`` / ``throttled`` /
        ``unknown``。限流后重试过时，``message`` 末尾会追加
        「已自动退避重试 N 次」。

    Raises:
        SubmitError: 路径不是 ``web`` / ``unified``。
        TypeError / ValueError: 参数不合法（含 ``throttle_retries`` /
            ``throttle_backoff`` 为负或类型不对）。
        RemoteError 子类: GET/POST 网络失败（注册请求不会自动重试）。

    Examples:
        >>> from gen4399 import RegistrationProfile, prepare_registration
        >>> p = RegistrationProfile("张三", "460206194611192084")
        >>> b = prepare_registration(p, path="unified", verify_username=False)
        >>> r = submit_registration(b)                 # doctest: +SKIP
        >>> r.kind                                       # doctest: +SKIP
        'success'
    """
    _validate_args(
        bundle, app_id, level, timeout, captcha, captcha_attempts, transport
    )
    for name, value in (
        ("throttle_retries", throttle_retries),
        ("throttle_backoff", throttle_backoff),
    ):
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise TypeError(f"{name} 必须是数字")
        if value < 0:
            raise ValueError(f"{name} 不能为负")
    if not isinstance(throttle_retries, int):
        raise TypeError("throttle_retries 必须是 int")

    started = time.monotonic()
    total_attempts = throttle_retries + 1
    for attempt in range(total_attempts):
        result = _submit_once(
            bundle,
            app_id=app_id,
            level=level,
            timeout=timeout,
            retry_policy=retry_policy,
            started=started,
            on_response=on_response,
            captcha=captcha,
            captcha_attempts=captcha_attempts,
            verify=verify,
            transport=transport,
        )
        if result.kind != "throttled" or attempt == total_attempts - 1:
            if attempt:
                result = _with_throttle_note(result, attempt)
            return result
        delay = throttle_backoff * (2 ** attempt)
        time.sleep(delay)


def _with_throttle_note(result: SubmitResult, attempts: int) -> SubmitResult:
    """在「限流后重试过」的结果上加一句说明（字段其余不变）。"""
    from dataclasses import replace

    return replace(
        result,
        message=f"{result.message}（已自动退避重试 {attempts} 次）",
    )


def _submit_once(
    bundle: RegistrationBundle,
    *,
    app_id: str,
    level: int,
    timeout: float,
    retry_policy: RetryPolicy | None,
    started: float,
    on_response: ResponseHook | None,
    captcha: CaptchaSolver | None,
    captcha_attempts: int,
    verify: bool,
    transport: "TransportOptions | None",
) -> SubmitResult:
    """按路径提交一次（不含限流退避）。"""
    if bundle.path == "web":
        return _submit_web(
            bundle,
            timeout=timeout,
            retry_policy=retry_policy,
            started=started,
            on_response=on_response,
            captcha=captcha,
            captcha_attempts=captcha_attempts,
            verify=verify,
            transport=transport,
        )
    return _submit_unified(
        bundle,
        app_id=app_id,
        level=level,
        timeout=timeout,
        retry_policy=retry_policy,
        started=started,
        on_response=on_response,
        captcha=captcha,
        captcha_attempts=captcha_attempts,
        verify=verify,
        transport=transport,
    )
