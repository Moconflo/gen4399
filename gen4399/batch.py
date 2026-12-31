"""批量注册编排：按传入顺序逐个处理身份，带节奏、跳过、落盘与汇总。

和 ``gen4399 submit``（CLI）的区别：

* 身份顺序与 ``profiles`` 的传入顺序完全一致，不会排序或随机打乱；随机性
  只用于每个身份处理完后的等待。
* 对每个身份独立调用
  :func:`~gen4399.registration.prepare_registration` →
  :func:`~gen4399.submit.submit_registration`；准备、提交或登录复核阶段抛出
  的 ``Gen4399Error`` / ``TypeError`` / ``ValueError`` / ``OSError`` 会被记录
  成 ``kind="error"``，不会中断整批。
* 断点续跑：只有传入 ``output``，且该账号文件里已存在一条 ``idcard_hash``
  与当前身份一致、``ok`` 为真的记录时，才会跳过这个身份。不传 ``output``
  时任何身份都不会被跳过；跳过的身份不计入 ``items``，只增加
  ``BatchSummary.skipped``，也不会触发 ``on_progress`` 或等待。
* 给了 ``output`` 时，``kind`` 为 ``success`` / ``unknown`` 的结果会在提交后
  立即追加到账号文件（含明文密码）；其它结果不写。追加发生在登录复核之前，
  写入失败只会改写该项的 ``message``，不会中断整批。
* 每次调用都会新建一个 :class:`BatchSummary`。

>>> from gen4399 import RegistrationProfile
>>> profiles = [RegistrationProfile("张三", "460206194611192084")]
>>> summary = run_batch(profiles)                    # doctest: +SKIP
>>> summary.success                                    # doctest: +SKIP
0
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field

from .account import account_record, append_account, load_accounts
from .core import Gen4399Error
from .registration import prepare_registration
from .submit import SubmitResult, submit_registration

__all__ = ["BatchItem", "BatchSummary", "run_batch"]


@dataclass(frozen=True, repr=False)
class BatchItem:
    """一个身份的执行结果。

    Attributes:
        index: 在传入 ``profiles`` 中的序号（从 1 开始；被跳过的身份照样占
            一个序号）。
        username: 准备阶段生成的用户名；准备或提交抛异常时为 ``"?"``。
        kind: 结果分类。一般来自 :class:`~gen4399.submit.SubmitResult`，另外
            可能是 ``"error"``（准备/提交失败）或 ``"login_failed"``
            （登录复核失败）。
        ok: 是否成功。
        message: 说明文字；写账号文件失败时会在末尾附上原因。
        elapsed: 该身份耗时（秒）。
    """

    index: int
    username: str
    kind: str
    ok: bool
    message: str
    elapsed: float = 0.0

    def __repr__(self) -> str:
        return (
            f"BatchItem(index={self.index}, username={self.username!r}, "
            f"kind={self.kind!r}, ok={self.ok!r})"
        )


@dataclass
class BatchSummary:
    """整批的汇总（每次 :func:`run_batch` 调用都会新建一个实例）。

    Attributes:
        items: 实际处理过的身份结果（不含被跳过的身份），按处理顺序排列。
        skipped: 因断点续跑被跳过的身份数。
        aborted: 是否提前结束；``stop_event`` 置位或连续失败达到
            ``max_failures`` 时为 True。
        elapsed: 整批耗时（秒，含等待时间）。
    """

    items: list[BatchItem] = field(default_factory=list)
    skipped: int = 0
    aborted: bool = False
    elapsed: float = 0.0

    @property
    def total(self) -> int:
        return len(self.items) + self.skipped

    @property
    def success(self) -> int:
        return sum(1 for i in self.items if i.ok)

    @property
    def failed(self) -> int:
        """失败的数量（``ok`` 为假）。"""
        return sum(1 for i in self.items if not i.ok)

    def by_kind(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.items:
            counts[item.kind] = counts.get(item.kind, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "success": self.success,
            "failed": self.failed,
            "skipped": self.skipped,
            "aborted": self.aborted,
            "elapsed": round(self.elapsed, 2),
            "by_kind": self.by_kind(),
            "items": [
                {
                    "index": i.index,
                    "username": i.username,
                    "kind": i.kind,
                    "ok": i.ok,
                    "message": i.message,
                }
                for i in self.items
            ],
        }


def _already_done(output: str | None, idcard: str) -> bool:
    """账号文件里是否已有这个身份证的成功记录（用于断点续跑）。

    只有同时满足以下条件才返回 True：

    * 传入了 ``output``；
    * 账号文件里存在 ``idcard_hash`` 等于 ``sha256(idcard)[:16]`` 且 ``ok``
      为真的记录。

    文件不存在、无法解析或没有匹配记录时返回 False。
    """
    if not output:
        return False
    import hashlib

    digest = hashlib.sha256(idcard.encode("utf-8")).hexdigest()[:16]
    for record in load_accounts(output):
        if record.get("idcard_hash") == digest and record.get("ok"):
            return True
    return False


def run_batch(
    profiles,
    *,
    path: str = "unified",
    captcha=None,
    transport=None,
    verify_username: bool = True,
    interval: float = 30.0,
    jitter: float = 0.0,
    max_failures: int = 0,
    output: str | None = None,
    verify_login: bool = False,
    on_progress=None,
    stop_event=None,
    rng: random.Random | None = None,
) -> BatchSummary:
    """依次注册一批身份。

    严格按 ``profiles`` 的传入顺序处理，不排序、不打乱。每个身份先执行
    :func:`prepare_registration`，再执行 :func:`submit_registration`。

    Args:
        profiles: :class:`~gen4399.RegistrationProfile` 列表。
        path: 注册路径，``web`` / ``unified``；默认 ``unified``。
        captcha: 验证码识别回调，原样传给提交层。
        transport: 代理 / 随机 UA 配置，原样传给准备与提交阶段。登录复核
            不使用它。
        verify_username: 准备阶段是否调用官方 ``isExist.do`` 查重，默认
            ``True``；为 False 时只做本地生成与校验（对应 CLI 的
            ``--offline``）。
        interval: 两个身份之间的基础间隔（秒），默认 30。在该身份已处理完
            且还有后续身份时等待。
        jitter: 额外随机抖动上限（秒），默认 0；实际等待
            ``interval + U(0, jitter)``。
        max_failures: 连续失败多少次就中止（0 表示不中止）。成功会把连续失败
            计数清零；被跳过的身份不计入。
        output: 账号文件路径。给定时才会落盘并启用断点续跑：``ok`` 为真且
            ``idcard_hash`` 匹配的身份会被跳过，``kind`` 为 ``success`` /
            ``unknown`` 的结果会被追加。不传则既不写文件也不跳过任何身份。
        verify_login: 提交成功（``result.ok``）后立刻用
            :func:`gen4399.login.login` 复核。复核只传用户名和密码，**不传**
            ``transport``、``timeout`` 或重试策略；复核失败时该项改为
            ``kind="login_failed"``、``ok=False``。账号记录在复核之前写入，
            因此复核失败不会改写文件里已追加的记录。
        on_progress: 可选回调 ``(index, total, item) -> None``；``index`` 从 1
            开始，``total`` 为 ``len(profiles)``。被跳过的身份不回调。
        stop_event: 可选 ``threading.Event``；每个身份开始前检查，置位后停止
            处理并把 ``summary.aborted`` 置为 True。
        rng: 随机源（测试可注入），只用于抽取 jitter。

    Returns:
        本次调用新建的 :class:`BatchSummary`。
    """
    rng = rng or random
    summary = BatchSummary()
    started = time.monotonic()
    failures = 0

    for index, profile in enumerate(profiles, 1):
        if stop_event is not None and stop_event.is_set():
            summary.aborted = True
            break
        if _already_done(output, profile.idcard):
            summary.skipped += 1
            continue

        item_started = time.monotonic()
        try:
            bundle = prepare_registration(
                profile,
                path=path,
                verify_username=verify_username,
                transport=transport,
            )
            result: SubmitResult = submit_registration(
                bundle,
                captcha=captcha,
                transport=transport,
            )
            item = BatchItem(
                index=index,
                username=bundle.username,
                kind=result.kind,
                ok=result.ok,
                message=result.message,
                elapsed=time.monotonic() - item_started,
            )
            if output and result.kind in ("success", "unknown"):
                try:
                    append_account(output, account_record(bundle, result))
                except OSError as exc:  # pragma: no cover - 磁盘问题
                    item = BatchItem(
                        index=index,
                        username=bundle.username,
                        kind=result.kind,
                        ok=result.ok,
                        message=f"{result.message}（写账号文件失败：{exc}）",
                        elapsed=item.elapsed,
                    )
            if verify_login and result.ok:
                from .login import login as do_login

                check = do_login(bundle.username, bundle.password)
                if not check.ok:
                    item = BatchItem(
                        index=index,
                        username=bundle.username,
                        kind="login_failed",
                        ok=False,
                        message=f"注册成功但登录复核失败：{check.message}",
                        elapsed=item.elapsed,
                    )
        except (Gen4399Error, TypeError, ValueError, OSError) as exc:
            item = BatchItem(
                index=index,
                username="?",
                kind="error",
                ok=False,
                message=str(exc),
                elapsed=time.monotonic() - item_started,
            )

        summary.items.append(item)
        if on_progress is not None:
            on_progress(index, len(profiles), item)

        failures = 0 if item.ok else failures + 1
        if max_failures and failures >= max_failures:
            summary.aborted = True
            break
        if index < len(profiles):
            wait = interval + (rng.uniform(0, jitter) if jitter else 0.0)
            if wait > 0:
                time.sleep(wait)

    summary.elapsed = time.monotonic() - started
    return summary
