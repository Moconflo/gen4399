"""图形验证码识别回调的现成实现（人工输入 / 外部命令 / 内置模板 / 落盘备查）。

:func:`gen4399.submit.submit_registration` 的 ``captcha`` 参数要求一个
``Callable[[bytes], str]``：入参是验证码图片的原始字节，返回识别出的文本。
本模块提供的现成实现分三类：

* 人工输入：:func:`prompt_captcha_solver` —— 把图片存成文件，提示人看图输入；
* 外部命令：:func:`command_captcha_solver` —— 调外部 OCR（图片走 stdin，结果走 stdout）；
* 内置识别：:func:`matcher_captcha_solver` —— 移植的 60×30 模板匹配
  （unified 路径的 ``captcha.do``，识别时需要本机 ImageMagick）；
  :func:`auto_captcha_solver` 会先用它、再试本机 tesseract、最后退回人工。

另有 :func:`save_captcha_images` 给任意 solver 套一层「识别前先把图片存到目录」，
以及按 CLI 参数组合的 :func:`make_solver`。web 路径的 150×45 自学习字库在
:mod:`gen4399.captcha_web`（``learning_captcha_solver``），不在这里。

纯标准库；只有图片放大（``magick``/``convert``）和 60×30 匹配器的解码需要
本机 ImageMagick，不可用时相应功能会退回原图或抛 :class:`CaptchaSolverError`。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from .core import Gen4399Error

__all__ = [
    "CaptchaSolver",
    "CaptchaSolverError",
    "auto_captcha_solver",
    "matcher_captcha_solver",
    "command_captcha_solver",
    "prompt_captcha_solver",
    "save_captcha_images",
]

#: 识别回调：图片原始字节 -> 验证码文本
CaptchaSolver = Callable[[bytes], str]


class CaptchaSolverError(Gen4399Error):
    """验证码识别回调/外部识别命令失败（可被 CLI 统一捕获）。"""


def _upscale(image: bytes, factor: int) -> bytes | None:
    """用本机 ImageMagick 把验证码放大（便于人眼识别）；不可用时返回 ``None``。

    只做灰度 + Lanczos 放大（输出 PNG），不改内容；``factor <= 1``、找不到
    ``magick`` / ``convert``、命令失败或超时（30 秒）都静默返回 ``None``。
    """
    if factor <= 1:
        return None
    tool = shutil.which("magick") or shutil.which("convert")
    if not tool:
        return None
    try:
        completed = subprocess.run(
            [tool, "-", "-colorspace", "Gray", "-filter", "Lanczos",
             "-resize", f"{factor * 100}%", "png:-"],
            input=image, capture_output=True, timeout=30, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0 or not completed.stdout:
        return None
    return completed.stdout


def _write_image(
    image: bytes,
    directory: str | os.PathLike[str],
    *,
    zoom: int = 1,
) -> Path:
    """把验证码图片写进目录，返回文件路径（文件名 ``captcha-<时间戳>.png``，带毫秒）。

    目录不存在会先创建；``zoom > 1`` 时优先写入本机 ImageMagick 放大后的 PNG
    （便于人眼识别），放大不可用则退回原图。写出的文件尽量设成 ``0600``
    （文件系统不支持 chmod 时忽略）。
    """
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    payload = _upscale(image, zoom)
    file_path = path / f"captcha-{stamp}.png"
    file_path.write_bytes(payload if payload is not None else image)
    try:
        os.chmod(file_path, 0o600)
    except OSError:  # pragma: no cover - 某些文件系统不支持 chmod
        pass
    return file_path


def save_captcha_images(
    solver: CaptchaSolver,
    directory: str | os.PathLike[str],
) -> CaptchaSolver:
    """给 ``solver`` 套一层：每次识别前先把图片存到 ``directory``。"""

    def wrapped(image: bytes) -> str:
        _write_image(image, directory)
        return solver(image)

    return wrapped


def prompt_captcha_solver(
    *,
    directory: str | os.PathLike[str] | None = None,
    zoom: int = 1,
    prompt_text: str = "请输入验证码：",
    input_fn: Callable[[str], str] = input,
    out: object = sys.stderr,
) -> CaptchaSolver:
    """人工识别：把图片写到磁盘并提示输入（适合本机/手机/图形界面）。

    Args:
        directory: 图片落地目录；``None`` 表示每次用一个新的临时目录
            （``tempfile.mkdtemp``）。
        zoom: 放大倍数（需要本机 ImageMagick；``1`` 表示不放大）。
            4399 的 unified 验证码只有 60×30，放大 6~8 倍人眼才好认；
            web 的验证码是 150×45。
        prompt_text: 提示语，原样传给 ``input_fn``。
        input_fn: 读取输入的函数（默认 :func:`input`，测试可替换）；返回值
            原样作为识别结果（不做 strip，由调用方处理）。
        out: 提示输出的流（默认 ``sys.stderr``）。

    Returns:
        ``solver(image_bytes) -> str``。
    """

    def solver(image: bytes) -> str:
        target = directory
        if target is None:
            target = tempfile.mkdtemp(prefix="gen4399-captcha-")
        path = _write_image(image, target, zoom=zoom)
        print(f"[验证码] 图片已保存：{path}", file=out)  # type: ignore[arg-type]
        return input_fn(prompt_text)

    return solver


def command_captcha_solver(
    command: str,
    *,
    timeout: float = 30.0,
) -> CaptchaSolver:
    """调外部命令识别：图片字节从 stdin 传入，stdout 的第一行作为结果。

    命令经 ``shell=True`` 执行。例：
    ``command_captcha_solver("tesseract stdin stdout -l eng --psm 8")``

    Args:
        command: 要执行的命令字符串。
        timeout: 命令超时（秒），默认 30。

    Returns:
        ``solver(image_bytes) -> str``；stdout 为空时返回空串（调用方会视作
        识别失败，web 路径会重新取图）。

    Raises:
        CaptchaSolverError: 命令超时或非 0 退出（错误信息里带 stderr 前 200 字符）。
    """

    def solver(image: bytes) -> str:
        try:
            completed = subprocess.run(
                command,
                input=image,
                shell=True,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise CaptchaSolverError(
                f"验证码命令超时（{timeout:g}s）"
            ) from exc
        if completed.returncode != 0:
            raise CaptchaSolverError(
                f"验证码命令退出码 {completed.returncode}："
                f"{completed.stderr.decode('utf-8', 'replace').strip()[:200]}"
            )
        text = completed.stdout.decode("utf-8", "replace").strip()
        return text.splitlines()[0] if text else ""

    return solver


#: 候选 OCR 命令（目前只列了 tesseract 一项；配上 ``shutil.which`` 使用，
#: 图片走 stdin、结果走 stdout）
_OCR_COMMANDS: tuple[tuple[str, str], ...] = (
    (
        "tesseract",
        "tesseract stdin stdout -l eng --psm 8 "
        "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    ),
)


def _find_ocr_command() -> str | None:
    """返回本机可用的 OCR 命令（找不到返回 ``None``）。"""
    for binary, command in _OCR_COMMANDS:
        if shutil.which(binary):
            return command
    return None


def matcher_captcha_solver() -> CaptchaSolver:
    """内置识别器（移植 guiwow1337/4399-captcha，专解 4399 的 60×30 验证码）。

    只认 60×30 的图（unified 路径的 ``captcha.do``），返回 4 个字符；调用时
    需要本机有 ImageMagick（``magick`` / ``convert``）。尺寸不符、解码失败或
    没有 ImageMagick 时抛 :class:`CaptchaSolverError`，调用方可据此回退到别的
    识别方式。web 路径的 150×45 验证码不适用，请用
    :func:`gen4399.captcha_web.learning_captcha_solver`。
    """

    def solver(image: bytes) -> str:
        from ._captcha_matcher import MatcherError, recognize

        try:
            return recognize(image)
        except MatcherError as exc:
            raise CaptchaSolverError(f"内置识别器不可用：{exc}") from exc

    return solver


def auto_captcha_solver(
    *,
    prompt_fallback: bool = True,
    timeout: float = 30.0,
) -> CaptchaSolver:
    """自动选一个识别方式：内置 matcher → 本机 OCR → 人工输入。

    构造时先探测本机环境：始终准备内置的 60×30 matcher；本机有 tesseract
    时再准备 OCR 命令。识别时的顺序是：

    1. :func:`matcher_captcha_solver`（只对 60×30 有效）；
    2. 本机 OCR（tesseract）；
    3. ``prompt_fallback=True`` 时用 :func:`prompt_captcha_solver` 人工输入
       （默认输出到 stderr、不落盘）。

    运行时若内置 matcher 与本机 OCR 都不行、且 ``prompt_fallback=False``，则抛
    :class:`CaptchaSolverError`（构造阶段不抛异常）。

    Args:
        prompt_fallback: 内置 matcher 与本机 OCR 都不行时是否退回人工输入。
        timeout: OCR 命令超时（秒）。

    Returns:
        ``solver(image_bytes) -> str``。
    """
    matcher = matcher_captcha_solver()
    command = _find_ocr_command()
    ocr = command_captcha_solver(command, timeout=timeout) if command else None

    def solver(image: bytes) -> str:
        try:
            return matcher(image)
        except CaptchaSolverError:
            pass
        if ocr is not None:
            return ocr(image)
        if prompt_fallback:
            return prompt_captcha_solver()(image)
        raise CaptchaSolverError(
            "内置识别器不适用于这张图，且本机没有 OCR；"
            "请改用 --captcha-prompt 人工输入，或用 --captcha-cmd 指定识别命令"
        )

    return solver
    # 注意：这个 raise 位于上面的 return 之后，实际不可达（历史遗留，未改逻辑）；
    # 「前两条路都失败且 prompt_fallback=False」时抛的是 solver 内部那个异常。
    raise CaptchaSolverError(
        "本机没有可用的 OCR 命令（未找到 tesseract）；"
        "请改用 --captcha-prompt 人工输入，或用 --captcha-cmd 指定识别命令"
    )


def make_solver(
    *,
    prompt: bool = False,
    command: str | None = None,
    directory: str | os.PathLike[str] | None = None,
    auto: bool = False,
    matcher: bool = False,
    zoom: int = 1,
    learn: str | None = None,
) -> CaptchaSolver | None:
    """按 CLI 参数组合出 solver；都不给时返回 ``None``（不识别验证码）。

    优先级：``learn``（web 自学习字库）> ``command`` > ``matcher`` > ``auto``
    > ``prompt``；都不选时返回 ``None``。

    * ``learn`` 分支：``learn is not None`` 时进入（``--captcha-learn`` 给了路径就
      用它，空串表示用默认字库），返回
      :func:`gen4399.captcha_web.learning_captcha_solver`；识别器「没把握」时的
      人工兜底按 ``command`` > ``prompt`` > 交互终端（``sys.stdin.isatty()``）
      自动 prompt 的顺序取。
    * 其余分支：``command`` / ``matcher`` / ``auto`` 三选一；或只有 ``prompt``
      时直接返回 :func:`prompt_captcha_solver`。
    * 给了 ``directory`` 时，除纯 ``prompt`` 分支外都会用
      :func:`save_captcha_images` 再包一层，把识别前的图片落盘。

    Args:
        prompt: 是否使用人工输入。
        command: 外部 OCR 命令。
        directory: 验证码图片落盘目录。
        auto: 是否用 :func:`auto_captcha_solver`（内置 matcher → OCR → 人工）。
        matcher: 是否用 :func:`matcher_captcha_solver`（60×30）。
        zoom: 人工输入/落盘时的放大倍数（需要 ImageMagick）。
        learn: web 自学习字库路径；``""`` 表示用默认字库。
    """
    if learn is not None:
        from .captcha_web import learning_captcha_solver

        fallback = None
        if command:
            fallback = command_captcha_solver(command)
        elif prompt:
            fallback = prompt_captcha_solver(directory=directory, zoom=zoom)
        elif sys.stdin.isatty():
            # 交互终端下自动兜底：字库没把握时直接问人，答对了再回填字库
            fallback = prompt_captcha_solver(directory=directory, zoom=zoom)
        solver: CaptchaSolver = learning_captcha_solver(
            learn or None, prompt=fallback
        )
        if directory is not None:
            solver = save_captcha_images(solver, directory)
        return solver
    if command:
        solver = command_captcha_solver(command)
    elif matcher:
        solver = matcher_captcha_solver()
    elif auto:
        solver = auto_captcha_solver()
    elif prompt:
        return prompt_captcha_solver(directory=directory, zoom=zoom)
    else:
        return None
    if directory is not None:
        solver = save_captcha_images(solver, directory)
    return solver
