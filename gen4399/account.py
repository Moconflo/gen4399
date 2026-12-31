"""账号记录：把一次注册结果追加到本地 JSON 文件，并做读取/去重/导出/复核。

``scripts/make_account.py`` 与 CLI 的 ``gen4399 accounts`` 子命令都复用这里的
函数；写在库里是为了让「跑一次拿一个号」的行为可以被脚本之外的调用方复用。

文件格式是一个 JSON 数组，每条记录由 :func:`account_record` 生成，形如::

    {"created_at": "...", "path": "unified", "username": "...",
     "password": "...", "kind": "success", "ok": true, "message": "...",
     "endpoint": "...", "http_status": 200,
     "idcard_masked": "110105********1893", "idcard_hash": "0123456789abcdef"}

:func:`load_accounts` 也接受单个 JSON 对象（包成单元素列表）；文件不存在、
损坏或不是数组/对象时返回空列表。写入由 :func:`append_account` 完成：先写
同目录的 ``<文件名>.tmp``（权限 0600），再 ``os.replace`` 覆盖目标文件，并
尽量把目标文件 chmod 为 0600。

注意：记录里含**明文密码**（以及身份证哈希和打码后的身份证号），不要写进
日志或共享目录。
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from .registration import RegistrationBundle
from .submit import SubmitResult

__all__ = [
    "check_accounts",
    "account_record",
    "append_account",
    "load_accounts",
    "dedupe_accounts",
    "accounts_to_csv",
    "accounts_to_jsonl",
    "account_stats",
]


def account_record(
    bundle: RegistrationBundle,
    result: SubmitResult,
    *,
    created_at: str | None = None,
) -> dict:
    """把 ``bundle + result`` 组成一条可落盘的账号记录。

    ``created_at`` 不传时用当前本地时区的 ISO 8601 时间（精确到秒）。
    ``idcard_hash`` 是身份证号明文的 SHA-256 前 16 位十六进制（用于断点续跑
    匹配），``idcard_masked`` 是打码后的证件号；密码按明文写入。
    """
    return {
        "created_at": created_at
        or datetime.now().astimezone().isoformat(timespec="seconds"),
        "path": result.path,
        "username": bundle.username,
        "password": bundle.password,
        "kind": result.kind,
        "ok": result.ok,
        "message": result.message,
        "endpoint": result.endpoint,
        "http_status": result.http_status,
        "idcard_masked": bundle.masked_idcard(),
        "idcard_hash": hashlib.sha256(
            str(getattr(bundle, "idcard", "")).encode("utf-8")
        ).hexdigest()[:16],
    }


def load_accounts(path: "str | os.PathLike[str]") -> list[dict]:
    """读取已有账号文件。

    文件不存在、读不了或不是合法 JSON 时返回空列表；顶层是对象时包成
    ``[对象]``，是数组时原样返回，其它类型返回空列表。不校验数组元素的
    具体结构。
    """
    file_path = Path(path)
    if not file_path.exists():
        return []
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(data, dict):
        return [data]
    return data if isinstance(data, list) else []


def append_account(
    path: "str | os.PathLike[str]",
    record: dict,
    *,
    warn=None,
) -> Path:
    """把 ``record`` 追加进 JSON 数组，替换写入并保持 0600。

    先读取已有记录（不存在或读不出时按空列表处理），追加 ``record``，写入同
    目录的 ``<文件名>.tmp``，再把临时文件 ``os.replace`` 成目标文件。

    Args:
        path: 目标文件。
        record: :func:`account_record` 产出的字典。
        warn: 目标文件存在但 :func:`load_accounts` 读不出任何记录（例如 JSON
            损坏、顶层是 ``null`` 或空数组）时的提示回调；默认写到 stderr。
            提示文案固定为「不是合法 JSON，将覆盖写入」。

    Returns:
        实际写入的路径（:class:`pathlib.Path`）。

    Raises:
        OSError: 临时文件或目标文件写不了。
    """
    file_path = Path(path)
    existing = load_accounts(file_path)
    if file_path.exists() and not existing:
        message = f"# 警告：{file_path} 不是合法 JSON，将覆盖写入"
        if warn is not None:
            warn(message)
        else:
            print(message, file=__import__("sys").stderr)
    existing.append(record)

    tmp = file_path.with_name(file_path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(
            fd,
            json.dumps(existing, ensure_ascii=False, indent=2).encode("utf-8"),
        )
    finally:
        os.close(fd)
    os.replace(tmp, file_path)
    try:
        os.chmod(file_path, 0o600)
    except OSError:  # pragma: no cover - 非 POSIX
        pass
    return file_path


def dedupe_accounts(records: list[dict]) -> tuple[list[dict], int]:
    """按 ``(username, password)`` 去重，保留最早的一条。

    缺失字段按 ``None`` 参与比较（例如两条都没有密码的记录视为重复）。

    Returns:
        ``(去重后的列表, 被去掉的条数)``。
    """
    seen: set[tuple] = set()
    out: list[dict] = []
    for record in records:
        key = (record.get("username"), record.get("password"))
        if key in seen:
            continue
        seen.add(key)
        out.append(record)
    return out, len(records) - len(out)


def _public(record: dict, *, include_secrets: bool) -> dict:
    """返回记录副本；``include_secrets=False`` 时把 ``password`` 换成
    ``password_masked``（非字符串或空密码时打码值也是空串）。"""
    if include_secrets:
        return dict(record)
    item = dict(record)
    password = item.pop("password", None)
    item["password_masked"] = (
        "*" * len(password) if isinstance(password, str) and password else ""
    )
    return item


_CSV_FIELDS = (
    "created_at", "path", "username", "password", "password_masked",
    "kind", "ok", "message", "endpoint", "http_status", "idcard_masked",
)


def accounts_to_csv(
    records: list[dict], *, include_secrets: bool = False
) -> str:
    """把账号记录渲染成 CSV 文本（表头固定，默认把密码打码）。

    列固定为 ``_CSV_FIELDS``；记录里多出的字段会被忽略，缺失的列留空。
    ``include_secrets=True`` 时直接输出``password`` 列（此时不会填
    ``password_masked``）。
    """
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=_CSV_FIELDS, extrasaction="ignore")
    writer.writeheader()
    for record in records:
        writer.writerow(_public(record, include_secrets=include_secrets))
    return buffer.getvalue()


def accounts_to_jsonl(
    records: list[dict], *, include_secrets: bool = False
) -> str:
    """把账号记录渲染成 JSON Lines 文本（默认把密码打码）。

    每条记录一行；非空输入以换行符结尾，空输入返回空串。
    """
    return "\n".join(
        json.dumps(_public(r, include_secrets=include_secrets), ensure_ascii=False)
        for r in records
    ) + ("\n" if records else "")


def account_stats(records: list[dict]) -> dict:
    """汇总：总数、成功数，以及按 ``kind`` / ``path`` 分组计数。

    缺失或为空的 ``kind`` / ``path`` 归到 ``"?"``；``ok`` 按真值计数。
    """
    by_kind: dict[str, int] = {}
    by_path: dict[str, int] = {}
    for record in records:
        kind = str(record.get("kind") or "?")
        path = str(record.get("path") or "?")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        by_path[path] = by_path.get(path, 0) + 1
    return {
        "total": len(records),
        "ok": sum(1 for r in records if r.get("ok")),
        "by_kind": by_kind,
        "by_path": by_path,
    }


def check_accounts(
    records: list[dict],
    *,
    timeout: float = 10.0,
    transport=None,
    limit: int | None = None,
    delay: float = 0.0,
    retry_policy=None,
) -> list[dict]:
    """逐个登录，确认账号是否仍然可用。

    缺少 ``username`` 或 ``password`` 的记录不会发起登录，直接返回
    ``kind="no_password"``；登录过程中抛出的任何异常都会被捕获成
    ``kind="error"``，不会中断这一批。

    Args:
        records: :func:`load_accounts` 读出来的记录列表。
        timeout: 单次登录超时（秒）。
        transport: 可选的代理 / UA 配置，原样传给 :func:`gen4399.login.login`。
        limit: 最多检查前多少条；``None`` 检查全部。
        delay: 两条登录之间的间隔（秒），只在第一条之后生效；登录接口对短时间
            高频请求会限流。
        retry_policy: 可选的 :class:`~gen4399.remote.RetryPolicy`，原样传给
            登录调用；``None`` 时由登录层使用默认策略。

    Returns:
        每条一个字典：``{"username", "kind", "ok", "message", "record"}``，
        其中 ``kind`` / ``ok`` / ``message`` 来自登录结果（或上面的
        ``no_password`` / ``error``），``record`` 是原始记录（便于回写）。
    """
    from .login import login as do_login

    import time

    results = []
    items = records[: limit if limit is not None else len(records)]
    for index, record in enumerate(items):
        if index and delay > 0:
            time.sleep(delay)
        username = record.get("username") or ""
        password = record.get("password") or ""
        if not username or not password:
            results.append(
                {
                    "username": username or "?",
                    "kind": "no_password",
                    "ok": False,
                    "message": "记录里没有密码，无法复核",
                    "record": record,
                }
            )
            continue
        try:
            outcome = do_login(
                username,
                password,
                timeout=timeout,
                transport=transport,
                retry_policy=retry_policy,
            )
        except Exception as exc:  # 网络问题不该中断整批
            results.append(
                {
                    "username": username,
                    "kind": "error",
                    "ok": False,
                    "message": str(exc),
                    "record": record,
                }
            )
            continue
        results.append(
            {
                "username": username,
                "kind": outcome.kind,
                "ok": outcome.ok,
                "message": outcome.message,
                "record": record,
            }
        )
    return results


def apply_check_results(
    records: list[dict], results: list[dict]
) -> tuple[list[dict], int]:
    """把复核结果回写到记录里。

    复核结果按 ``username`` 匹配（同一个用户名有多条结果时以最后一条为准）。
    对每条原始记录：

    * 对应结果 ``ok`` 为真：写入 ``kind="success"``、``ok=True`` 和
      ``verified_at``（当前本地时间，精确到秒）。
    * 对应结果 ``kind="rejected"`` 且 ``message`` 含「用户不存在」或
      「密码错误」：只写入 ``dead=True``，不改 ``kind`` / ``ok``。
    * 其它情况（例如 ``unknown`` / ``error`` / ``no_password``）：记录原样保留。

    Returns:
        ``(更新后的记录列表, 变更条数)``；``changed`` 只统计实际发生变化的记录。
    """
    by_username = {r["username"]: r for r in results}
    changed = 0
    updated = []
    for record in records:
        item = by_username.get(record.get("username") or "")
        if item is None:
            updated.append(record)
            continue
        new = dict(record)
        if item["ok"]:
            new["kind"] = "success"
            new["ok"] = True
            new["verified_at"] = datetime.now().astimezone().isoformat(
                timespec="seconds"
            )
        elif item["kind"] == "rejected" and any(
            kw in item["message"] for kw in ("用户不存在", "密码错误")
        ):
            # 只有明确文案才判死；空响应/验证码多半是登录被限流，不能当账号失效
            new["dead"] = True
        else:
            updated.append(record)
            continue
        if new != record:
            changed += 1
        updated.append(new)
    return updated, changed
