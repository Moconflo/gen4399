"""终端显示宽度工具：让中文标签的表格也能对齐。

Python 的 ``str.ljust`` / 格式化是按字符（code point）计数，
而 CJK 字符在终端通常占 2 列，直接 padding 会导致列错位。
本模块按 ``unicodedata.east_asian_width`` 分类：``W`` / ``F`` 计 2 列，
其余类别计 1 列。
"""

from __future__ import annotations

from unicodedata import east_asian_width

__all__ = ["display_width", "pad"]


def _char_width(ch: str) -> int:
    """单字符显示宽度：east_asian_width 为 ``W`` / ``F`` 时 2，其余 1。"""
    if unicodedata_east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    """返回字符串在等宽终端下的显示宽度（``W`` / ``F`` 类字符按 2 列计）。"""
    return sum(_char_width(ch) for ch in text)


def pad(text: str, width: int, *, align: str = "left", fill: str = " ") -> str:
    """按**显示宽度**在一侧填充，返回补齐后的字符串。

    Args:
        text: 原文本（必须已转成 str）。
        width: 目标显示宽度（按 :func:`display_width` 计算）。
        align: ``"left"`` / ``"right"`` / ``"center"``；其它值按 ``"left"``
            处理。
        fill: 填充字符串，按缺口值重复；传空串时不增加宽度。若 ``fill`` 不是
            单列宽度的单字符（例如传多字符或全角字符），需要补齐时实际显示
            宽度会超过 ``width``。

    Returns:
        补齐后的字符串；原文已达到目标宽度时原样返回。
    """
    gap = width - display_width(text)
    if gap <= 0:
        return text
    if align == "right":
        return fill * gap + text
    if align == "center":
        left = gap // 2
        return fill * left + text + fill * (gap - left)
    return text + fill * gap


# ``unicodedata.east_asian_width`` 的薄封装：模块内统一经它读取宽度分类。
def unicodedata_east_asian_width(ch: str) -> str:
    """``unicodedata.east_asian_width`` 的薄封装。"""
    return east_asian_width(ch)
