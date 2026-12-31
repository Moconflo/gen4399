"""4399 60×30 验证码识别（移植自 guiwow1337/4399-captcha 的 matcher.c）。

算法（见上游 README/matcher.c）：白底 + 细条纹 + 4 个互相叠压的彩色字形。
本实现用「包含判定」而不是相关/IoU：

1. 逐像素取 **RGB 均值** ``(R+G+B)//3 < 170`` 记为墨（不是 ImageMagick 的加权
   灰度；两者对彩色字形结果不同，见 :func:`_decode_ppm`）；
2. 25 个手扣字形模板在 4 个槽位的列窗口内滑动，行方向也允许滑出图外
   （图外的墨像素既不算溢出也不算界内，直接忽略）；
3. 每个槽位挑「溢出最少」的模板；溢出相同时取模板占用行数更少的
   （``len(row_masks)``，即不同 ``dy`` 的行数）；并要求界内墨像素数
   ``ov`` 不少于该模板数据里的 ``need``（约为模板墨量的 60%）；
4. 4 个槽位各得 1 个字符拼成结果；某槽位没有任何模板满足条件时该位为 ``?``。

上游 README 对同一批验证码报 100% 正确率；本移植沿用其常量与判据，但**本
仓库没有对批量样本复测过准确率**。本模块只适用于 60×30（unified 路径）；
web 的 150×45 验证码请用 :mod:`gen4399.captcha_web`。

依赖：解码用本机 ImageMagick（``magick`` / ``convert``），转成 8 位 RGB PPM
（必须保留 RGB，理由见 :func:`_decode_ppm`）。

License: MIT, Copyright (c) 2026 _zrs（数据见 _captcha_templates.py）。
"""

from __future__ import annotations

import shutil
import subprocess

from ._captcha_templates import INK_OFF, TEMPLATES

__all__ = ["recognize", "MatcherError", "IMAGE_WIDTH", "IMAGE_HEIGHT"]

IMAGE_WIDTH = 60
IMAGE_HEIGHT = 30
_PADY = 16
_PADX = 16
_THR = 170
_IMG_MASK = (1 << IMAGE_WIDTH) - 1


class MatcherError(RuntimeError):
    """识别失败（解码不了 / 尺寸不对 / 没有可用的解码工具）。"""


def _build_templates():
    """把 :data:`~gen4399._captcha_templates.TEMPLATES` 展开成匹配用的结构。

    每条变成 ``(字符, need, clo, chi, ((dy, 行掩码), ...))``：墨像素偏移按
    ``(dy, dx)`` 两两成对，同一 ``dy`` 的 ``dx`` 合并成一行位掩码。

    Returns:
        长度为 25 的元组列表（每次导入时构建一次，见 ``_TMPL``）。
    """
    built = []
    for ch, _th, _tw, nink, need, off, clo, chi in TEMPLATES:
        rows: dict[int, int] = {}
        for j in range(nink):
            dy = INK_OFF[off + 2 * j]
            dx = INK_OFF[off + 2 * j + 1]
            rows[dy] = rows.get(dy, 0) | (1 << dx)
        built.append((ch, need, clo, chi, tuple(rows.items())))
    return tuple(built)


_TMPL = _build_templates()


def _decode_ppm(image: bytes) -> bytes:
    """用 ImageMagick 把任意图片转成 8 位 RGB PPM。

    注意必须保留 RGB：上游用 ``(R+G+B)/3`` 做二值化，而 ImageMagick 的
    灰度是加权亮度，对彩色字形结果会不一样（这点差异足以让识别全错）。
    """
    tool = shutil.which("magick") or shutil.which("convert")
    if not tool:
        raise MatcherError(
            "需要本机 ImageMagick（magick/convert）来解码验证码图片"
        )
    try:
        completed = subprocess.run(
            [tool, "-", "-depth", "8", "ppm:-"],
            input=image,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise MatcherError(f"调用 ImageMagick 失败：{exc}") from exc
    if completed.returncode != 0 or not completed.stdout:
        raise MatcherError("ImageMagick 解码验证码失败")
    return completed.stdout


def _ink_rows(image: bytes) -> list[int]:
    """把图片转成逐行的墨位图（bit x = 列 x）。

    尺寸不是 60×30 时抛 :class:`MatcherError`（图片解码与二值化见
    :func:`_decode_ppm` 与 :func:`recognize`）。
    """
    ppm = _decode_ppm(image)
    if not ppm.startswith(b"P6"):
        raise MatcherError("不是 PPM 数据")
    parts = ppm.split(b"\n", 3)
    if len(parts) < 4:
        raise MatcherError("PPM 头不完整")
    width, height = (int(v) for v in parts[1].split())
    data = parts[3]
    if (width, height) != (IMAGE_WIDTH, IMAGE_HEIGHT):
        raise MatcherError(f"尺寸是 {width}x{height}，不是 60x30")
    rows = []
    for y in range(height):
        base = y * width * 3
        bits = 0
        for x in range(width):
            i = base + x * 3
            if (data[i] + data[i + 1] + data[i + 2]) // 3 < _THR:
                bits |= 1 << x
        rows.append(bits)
    return rows


def classify(rows: list[int]) -> str:
    """对 4 个槽位各挑一个模板，返回 4 个字符。

    ``rows`` 是 :func:`_ink_rows` 的输出（每行一个 60 位掩码）。某槽位没有
    候选时该位输出 ``?``；重叠笔画的取舍见模块说明。
    """
    out = []
    for slot in range(4):
        best_vio = 10 ** 9
        best_ink = -1
        best_ch = "?"
        for ch, need, clo, chi, row_masks in _TMPL:
            for anchor_r in range(IMAGE_HEIGHT + _PADY):
                iy0 = anchor_r - _PADY
                for anchor_c in range(clo[slot], chi[slot] + 1):
                    ix0 = anchor_c - _PADX
                    vio = 0
                    ov = 0
                    too_much = False
                    for dy, mask in row_masks:
                        iy = iy0 + dy
                        if iy < 0 or iy >= IMAGE_HEIGHT:
                            continue
                        shifted = (
                            (mask << ix0) & _IMG_MASK
                            if ix0 >= 0
                            else (mask >> -ix0)
                        )
                        if not shifted:
                            continue
                        ov += shifted.bit_count()
                        vio += (shifted & ~rows[iy] & _IMG_MASK).bit_count()
                        if vio > best_vio:
                            too_much = True
                            break
                    if too_much or ov < need:
                        continue
                    if vio < best_vio or (
                        vio == best_vio and len(row_masks) < best_ink
                    ):
                        best_vio = vio
                        best_ink = len(row_masks)
                        best_ch = ch
        out.append(best_ch)
    return "".join(out)


def recognize(image: bytes) -> str:
    """识别一张 60×30 的 4399 验证码（unified 路径的 ``captcha.do``），返回 4 个字符。

    Args:
        image: 验证码图片原始字节（JPEG/PNG 等，交给 ImageMagick 解码）。

    Raises:
        MatcherError: 解码失败、尺寸不是 60×30 或本机没有 ImageMagick。
    """
    return classify(_ink_rows(image))
