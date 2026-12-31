"""验证码识别回调的公开入口（实现在 :mod:`gen4399._captcha` 与 :mod:`gen4399.captcha_web`）。

``captcha=`` 参数要的是 ``Callable[[bytes], str]``：入参是验证码图片原始字节，
返回识别文本。按识别方式分，可用的现成实现::

    from gen4399.captcha import prompt_captcha_solver     # 存图 + 人工输入
    from gen4399.captcha import command_captcha_solver    # 调外部 OCR 命令
    from gen4399.captcha import auto_captcha_solver       # 内置 matcher → OCR → 人工
    from gen4399.captcha import matcher_captcha_solver    # 内置模板匹配（60×30，unified）
    from gen4399.captcha import learning_captcha_solver   # web 150×45 自学习字库
    from gen4399.captcha import save_captcha_images       # 识别前先把图片落盘
    from gen4399.captcha import make_solver               # 按 CLI 参数组合出一个

注意：本库**内置了两种自动识别器**——60×30 的模板 matcher（unified 路径）和
150×45 的自学习字库（web 路径）——因此并非「不做自动识别」；但它们都不保证
成功，识别抛错或结果为空时仍需要人工输入或外部 OCR 兜底。
"""

from __future__ import annotations

from ._captcha import (
    CaptchaSolver,
    CaptchaSolverError,
    auto_captcha_solver,
    command_captcha_solver,
    make_solver,
    matcher_captcha_solver,
    prompt_captcha_solver,
    save_captcha_images,
)
from .captcha_web import (
    WebCaptchaBank,
    benchmark,
    learning_captcha_solver,
    segment_glyphs,
)

__all__ = [
    "CaptchaSolver",
    "CaptchaSolverError",
    "auto_captcha_solver",
    "matcher_captcha_solver",
    "command_captcha_solver",
    "prompt_captcha_solver",
    "save_captcha_images",
    "make_solver",
    "learning_captcha_solver",
    "WebCaptchaBank",
    "segment_glyphs",
    "benchmark",
]
