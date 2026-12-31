"""内置 4399 注册规则的版本与来源信息。

4399 前端规则可能变化，这里记录本版本库内规则快照的版本、核对日期与来源。
版本/日期/来源由 :mod:`gen4399` 顶层再导出；``scripts/verify_rules.py`` 还会
用到下面的 ``RULE_KEYWORDS`` 做定期回归。
"""

from __future__ import annotations

#: 本库内置规则的快照版本
RULES_VERSION = "4399-2026-11"

#: 最近一次人工核对日期（ISO）
RULES_CHECKED_AT = "2026-11-07"

#: 规则来源页面
RULES_SOURCES = (
    "https://web.4399.com/user/reg.php",
    "https://u.4399.com/register.html",
    "https://ptlogin.4399.com/ptlogin/regFrame.do",
)

#: ``scripts/verify_rules.py`` 检查页面时要求命中的关键字符串
RULE_KEYWORDS = (
    "CheakPWD",
    "CheakUsername",
    "6~20",
    "字母和数字",
)

__all__ = [
    "RULES_VERSION",
    "RULES_CHECKED_AT",
    "RULES_SOURCES",
    "RULE_KEYWORDS",
]
