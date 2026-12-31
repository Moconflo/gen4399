#!/usr/bin/env python3
"""冒烟检查：4399 注册规则页面是否还包含我们依赖的关键字。

用法::

    python scripts/verify_rules.py            # 检查内置来源 RULES_SOURCES
    python scripts/verify_rules.py URL ...    # 检查指定 URL

默认逐个 GET ``RULES_SOURCES`` 里的页面，检查 ``RULE_KEYWORDS``（注册页的
校验函数名、用户名长度提示等）是否仍全部出现；也可以传入自定义 URL。
只做 GET + 子串搜索，不提交任何数据。每个页面最多读 2 MiB，超时 15 秒。

退出码：0 = 全部命中；1 = 有关键字缺失（规则可能变了）；2 = 有 URL 网络错误
（遇到即返回，不再检查后续 URL）。
"""

from __future__ import annotations

import sys
import urllib.error
import urllib.request

from gen4399._rules import RULE_KEYWORDS, RULES_SOURCES, RULES_VERSION

TIMEOUT = 15
UA = "Mozilla/5.0 (compatible; gen4399-rules-check)"


def fetch(url: str) -> str:
    """GET 一个规则页面，返回最多 2 MiB 的解码文本（非法字节替换掉）。"""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read(2 * 1024 * 1024).decode("utf-8", errors="replace")


def main(argv: list[str]) -> int:
    """检查给定 URL（默认内置来源）并返回进程退出码。"""
    urls = argv or list(RULES_SOURCES)
    missing_total = 0
    for url in urls:
        print(f"== {url} ==")
        try:
            html = fetch(url)
        except (urllib.error.URLError, OSError) as exc:
            print(f"  网络错误: {exc}", file=sys.stderr)
            return 2
        missing = [kw for kw in RULE_KEYWORDS if kw not in html]
        if missing:
            missing_total += len(missing)
            print(f"  缺少关键字: {missing}")
        else:
            print(f"  OK（规则版本 {RULES_VERSION} 的关键字全部命中）")
    return 1 if missing_total else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
