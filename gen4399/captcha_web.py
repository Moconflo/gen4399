"""web 图形验证码（150×45）的自学习识别器。

为什么不能像 unified 那样直接用模板：web 这套验证码有两种渲染风格
（细线描边 + 3D 实心块），而且带斜体，跟 unified 的 60×30 不是同一套字形。
早期实测（当时的数据）：把 150×45 缩到 60×30 再套 unified 模板、或者用 9 个
样本做模板匹配，字符准确率都只有 18%~33%，不够用，所以没有采用。

这里的做法是「自学习」：

* :func:`segment_glyphs` 用列投影把 4 个字形切开（不足/多出 4 段时按墨量切开、
  按间隙合并），再对每个字形做 Zhang-Suen **骨架化**（描边和实心块细化后形状
  接近）并归一化到 24×32；
* 匹配用 chamfer 距离（24×32 网格上的两遍扫描曼哈顿距离变换）+ 相邻 ±1 像素
  平移增强，做最近邻；
* 自学习：服务端 ``verifyCode`` 判定通过（``accepted=True``）时，把这 4 个字形
  连同答案写进字库（:func:`learning_captcha_solver` 的 ``solver.feedback``），
  每个字符最多留 12 个样本。用得越多越准。

字库默认在 ``~/.gen4399/web_captcha_bank.json``；用默认路径且读出来是空的时候，
:class:`WebCaptchaBank` 会回退到随库附带的种子字库（见 :func:`seed_bank_path`）。
解码与 unified 一样依赖本机 ImageMagick（``magick`` / ``convert``）。

>>> from gen4399.captcha_web import learning_captcha_solver
>>> solver = learning_captcha_solver()      # doctest: +SKIP
>>> solver(png_bytes)                       # doctest: +SKIP
'98FW'
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from ._captcha import CaptchaSolverError

__all__ = [
    "WebCaptchaBank",
    "learning_captcha_solver",
    "default_bank_path",
    "segment_glyphs",
    "benchmark",
]

#: 字形归一化后的画布尺寸
_W, _H = 24, 32
#: 二值化阈值（RGB 均值）
_THR = 190
#: 每个字符最多保留多少个样本
_MAX_PER_CHAR = 12
#: chamfer 距离超过这个值就不敢认（交给人工）
_MAX_DISTANCE = 4.2


def default_bank_path() -> Path:
    """默认字库位置（``~/.gen4399/web_captcha_bank.json``）。

    该文件由 :meth:`WebCaptchaBank.save` 在自学习写入时创建（权限 ``0600``），
    用户首次使用前通常并不存在。
    """
    return Path.home() / ".gen4399" / "web_captcha_bank.json"


def seed_bank_path() -> Path:
    """随库附带的种子字库（``_web_captcha_seed.json``）。

    内容是 JSON 对象 ``字符 -> [字形样本, ...]``：**29 个字符、共 414 个字形
    样本**（字符集 ``23789ABCDEFGHJKLMNPQRSTUVWXYZ``，即不含 ``0/1/4/5/6/I/O``）。
    每个字形是 :func:`_pack` 压缩后的点集字符串，不是原始图片。个别字符的样本数
    超过 :data:`_MAX_PER_CHAR`（如 ``C`` 27 个、``E`` 31 个），加载时会全部读入，
    之后 :meth:`WebCaptchaBank.add` 新增时才会按上限 12 个滚动淘汰。
    """
    return Path(__file__).with_name("_web_captcha_seed.json")


def _decode(image: bytes) -> tuple[int, int, bytes]:
    """用 ImageMagick 把任意图片解成 RGB 像素（8 位 PPM）。

    Returns:
        ``(宽, 高, 像素数据)``。

    Raises:
        CaptchaSolverError: 找不到 ImageMagick、解码失败或 PPM 头异常。
    """
    tool = shutil.which("magick") or shutil.which("convert")
    if tool is None:
        raise CaptchaSolverError("需要 ImageMagick（magick/convert）来解码验证码图片")
    proc = subprocess.run(
        [tool, "-", "-depth", "8", "ppm:-"], input=image, capture_output=True
    )
    if proc.returncode != 0 or not proc.stdout.startswith(b"P6"):
        raise CaptchaSolverError("验证码图片解码失败")
    parts = proc.stdout.split(b"\n", 3)
    if len(parts) < 4:
        raise CaptchaSolverError("验证码图片格式异常")
    width, height = (int(v) for v in parts[1].split())
    return width, height, parts[3]


def _rows(image: bytes) -> tuple[int, int, list[int]]:
    """二值化成逐行墨位图（RGB 均值 < :data:`_THR` 记为墨）。

    Returns:
        ``(宽, 高, 每行一个位掩码的列表)``。
    """
    width, height, data = _decode(image)
    rows = []
    for y in range(height):
        bits = 0
        base = y * width * 3
        for x in range(width):
            i = base + x * 3
            if (data[i] + data[i + 1] + data[i + 2]) // 3 < _THR:
                bits |= 1 << x
        rows.append(bits)
    return width, height, rows


def _spans(width: int, height: int, rows: list[int]) -> list[tuple[int, int]]:
    """按列投影找墨迹区间：先取连续有墨的列，再合并间距 <= 2 的相邻区间。

    最后交给 :func:`_force_four` 整理成 4 段（返回的区间数不保证一定是 4）。
    """
    cols = [sum(1 for y in range(height) if rows[y] >> x & 1) for x in range(width)]
    spans: list[tuple[int, int]] = []
    start = None
    for x in range(width):
        if cols[x] and start is None:
            start = x
        elif not cols[x] and start is not None:
            spans.append((start, x - 1))
            start = None
    if start is not None:
        spans.append((start, width - 1))
    merged: list[tuple[int, int]] = []
    for a, b in spans:
        if merged and a - merged[-1][1] <= 2:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return _force_four(merged, cols)


def _force_four(
    spans: list[tuple[int, int]], cols: list[int]
) -> list[tuple[int, int]]:
    """把列投影得到的区间强行整理成 4 段。

    验证码固定 4 个字符，但 3D 块状字形常和相邻字符粘在一起（得到 3 段），
    或者噪声把某一笔断开（得到 5 段）。这里按「墨量最少处」切开、
    按「间隙最小」合并。
    """
    spans = list(spans)
    while len(spans) > 4:
        gaps = [
            (spans[i + 1][0] - spans[i][1], i) for i in range(len(spans) - 1)
        ]
        _, idx = min(gaps)
        spans[idx] = (spans[idx][0], spans[idx + 1][1])
        del spans[idx + 1]
    while len(spans) < 4 and spans:
        # 找最宽的一段，在中间区域墨量最少的列切开
        widest = max(range(len(spans)), key=lambda i: spans[i][1] - spans[i][0])
        a, b = spans[widest]
        if b - a < 4:
            break
        lo, hi = a + 2, b - 2
        cut = min(range(lo, hi + 1), key=lambda x: cols[x]) if hi >= lo else (a + b) // 2
        spans[widest:widest + 1] = [(a, cut), (cut + 1, b)]
    return spans


def _thin(sub: list[list[int]], max_iter: int = 40) -> list[list[int]]:
    """Zhang-Suen 细化（把描边 / 实心块都收敛成单像素骨架）。

    原地修改 ``sub``（1 为墨、0 为底），最多迭代 ``max_iter`` 轮；边缘一圈不参与
    判定。返回同一个列表。
    """
    h, w = len(sub), len(sub[0])
    changed = True
    iteration = 0
    while changed and iteration < max_iter:
        changed = False
        iteration += 1
        for step in (0, 1):
            marked = []
            for y in range(1, h - 1):
                row_up, row, row_dn = sub[y - 1], sub[y], sub[y + 1]
                for x in range(1, w - 1):
                    if not row[x]:
                        continue
                    p = [
                        row_up[x], row_up[x + 1], row[x + 1], row_dn[x + 1],
                        row_dn[x], row_dn[x - 1], row[x - 1], row_up[x - 1],
                    ]
                    total = sum(p)
                    if total < 2 or total > 6:
                        continue
                    transitions = sum(
                        1 for i in range(8) if p[i] == 0 and p[(i + 1) % 8] == 1
                    )
                    if transitions != 1:
                        continue
                    p2, p4, p6, p8 = p[0], p[2], p[4], p[6]
                    if step == 0:
                        if p2 and p4 and p6:
                            continue
                        if p4 and p6 and p8:
                            continue
                    else:
                        if p2 and p4 and p8:
                            continue
                        if p2 and p6 and p8:
                            continue
                    marked.append((y, x))
            for y, x in marked:
                sub[y][x] = 0
                changed = True
    return sub


def _normalize(points: set[tuple[int, int]]) -> list[list[int]]:
    """把字形点集按外接框拉伸到 :data:`_W` × :data:`_H` 画布。

    空点集返回空列表；输出是按 ``(x, y)`` 排序的去重点列表。
    """
    if not points:
        return []
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    gw = max(1, x1 - x0)
    gh = max(1, y1 - y0)
    out = set()
    for x, y in points:
        nx = min(_W - 1, max(0, (x - x0) * _W // gw))
        ny = min(_H - 1, max(0, (y - y0) * _H // gh))
        out.add((nx, ny))
    return [[x, y] for x, y in sorted(out)]


def segment_glyphs(image: bytes) -> list[list[list[int]]]:
    """把验证码切成 4 个归一化字形（骨架点集）。

    Returns:
        长度为 4 的列表，每项是该字形的 ``[[x, y], ...]`` 归一化骨架点集；
        解码失败、切不出 4 段、或某段没有任何墨像素时返回空列表 ``[]``。
    """
    try:
        width, height, rows = _rows(image)
    except CaptchaSolverError:
        return []
    spans = _spans(width, height, rows)
    if len(spans) != 4:
        return []
    glyphs = []
    for x0, x1 in spans:
        ys = [y for y in range(height) if any(rows[y] >> x & 1 for x in range(x0, x1 + 1))]
        if not ys:
            return []
        y0, y1 = min(ys), max(ys)
        sub = [
            [1 if (rows[y] >> x & 1) else 0 for x in range(x0, x1 + 1)]
            for y in range(y0, y1 + 1)
        ]
        thinned = _thin(sub)
        pts = {
            (x0 + x, y0 + y)
            for y in range(len(thinned))
            for x in range(len(thinned[0]))
            if thinned[y][x]
        }
        glyphs.append(_normalize(pts))
    return glyphs


#: 打包字符集：x(0-23) 和 y(0-31) 各占一个字符
_PACK = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _pack(points: list[list[int]]) -> str:
    """把点集压成一个短字符串（每点 2 字符，x/y 各查 :data:`_PACK`），用于字库存储。"""
    return "".join(_PACK[x] + _PACK[y] for x, y in points)


def _unpack(text: str) -> list[list[int]]:
    """``_pack`` 的逆运算；也兼容 ``[[x, y], ...]`` 的旧格式。"""
    if isinstance(text, list):
        return text
    return [
        [_PACK.index(text[i]), _PACK.index(text[i + 1])]
        for i in range(0, len(text) - 1, 2)
    ]


#: 数据增强：每个样本再生成 ±1 像素平移的变体（早期实测当时字符准确率
#: 73% → 80%，当前未复测；只用于匹配，不写回字库）
_SHIFTS = ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))


def _variants(points: list[list[int]]) -> list[list[list[int]]]:
    """生成平移增强后的变体（用于匹配，不写回字库）。

    返回 5 个点集：原样 + 右/左/下/上各平移 1 像素（平移后夹到画布内）。
    """
    out = [points]
    for dx, dy in _SHIFTS[1:]:
        out.append(
            [
                [min(_W - 1, max(0, x + dx)), min(_H - 1, max(0, y + dy))]
                for x, y in points
            ]
        )
    return out


def _distance_map(points: list[list[int]]) -> list[int]:
    """对 24×32 网格做一次距离变换，之后求 chamfer 就是 O(点数)。

    曼哈顿距离用两遍扫描（前向 + 后向）即可，纯整数运算。
    """
    inf = 10_000
    grid = [inf] * (_W * _H)
    for x, y in points:
        grid[y * _W + x] = 0
    # 前向
    for y in range(_H):
        for x in range(_W):
            idx = y * _W + x
            best = grid[idx]
            if x:
                best = min(best, grid[idx - 1] + 1)
            if y:
                best = min(best, grid[idx - _W] + 1)
            grid[idx] = best
    # 后向
    for y in range(_H - 1, -1, -1):
        for x in range(_W - 1, -1, -1):
            idx = y * _W + x
            best = grid[idx]
            if x + 1 < _W:
                best = min(best, grid[idx + 1] + 1)
            if y + 1 < _H:
                best = min(best, grid[idx + _W] + 1)
            grid[idx] = best
    return grid


def _chamfer(points: list[list[int]], dmap: list[int]) -> float:
    """单侧 chamfer 距离：``points`` 各点到 ``dmap`` 对应距离的平均值（空点集给 99.0）。"""
    if not points:
        return 99.0
    return sum(dmap[y * _W + x] for x, y in points) / len(points)


def _distance(a: list[list[int]], b: list[list[int]]) -> float:
    """两个字形点集的双向平均 chamfer 距离（任一方为空时给 99.0）。

    目前模块内没有调用它的地方（匹配走 :meth:`WebCaptchaBank.rank` 里的内联
    计算，以便复用缓存的距离变换）；保留作对照用。
    """
    if not a or not b:
        return 99.0
    return (_chamfer(a, _distance_map(b)) + _chamfer(b, _distance_map(a))) / 2


class WebCaptchaBank:
    """字形字库：``字符 -> [归一化骨架点集, ...]``。

    构造时读取 ``path``（不给就用 :func:`default_bank_path`）；若读出来是空的、
    且用的正是默认路径，就把随库附带的种子字库（:func:`seed_bank_path`）读进
    内存作为初始样本，但 ``self.path`` 仍指向用户字库路径——之后 :meth:`save`
    写用户字库，不会改写包内种子文件。显式传入的其它路径为空时**不会**回退种子。

    每个字符最多保留 :data:`_MAX_PER_CHAR`（12）个样本（超出时 :meth:`add`
    丢掉最旧的一个）。:meth:`save` 用「写临时文件 + ``os.replace``」的原子方式
    写回，文件权限 ``0600``；磁盘上的格式是 ``字符 -> [压缩点集字符串, ...]``。
    """

    def __init__(self, path: "str | os.PathLike[str] | None" = None) -> None:
        self.path = Path(path) if path is not None else default_bank_path()
        self.glyphs: dict[str, list[list[list[int]]]] = {}
        self._maps: dict[tuple, list[int]] = {}
        self.load()
        if not self.glyphs and Path(self.path) == default_bank_path():
            # 用户字库还不存在 → 先用随库附带的种子，保证开箱即用；
            # 只读种子到内存，self.path 保持用户字库路径，保存时写用户字库。
            self._load_from(seed_bank_path())

    def _load_from(self, path: Path) -> None:
        """从 ``path`` 读一份字库到 ``self.glyphs``（读不到就保持原样）。"""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(raw, dict):
            self.glyphs = {
                str(k): [_unpack(g) for g in v if g]
                for k, v in raw.items()
                if isinstance(v, list)
            }

    def load(self) -> None:
        """从 ``self.path`` 读字库；文件不存在、不是合法 JSON 或结构不符时保持原样。

        磁盘格式是 ``{字符: [压缩点集字符串, ...]}``；``_unpack`` 也兼容旧格式
        ``[[x, y], ...]``。读到后整份替换 ``self.glyphs``（不合并），本方法
        也不清空匹配缓存 ``_maps``（由 :meth:`add` 清空）。
        """
        self._load_from(self.path)

    def save(self) -> None:
        """把字库写回 ``self.path``（先写 ``<name>.tmp`` 再 ``os.replace``，权限 0600）。

        目录不存在会创建；写入内容为 ``{字符: [压缩点集字符串, ...]}`` 的 UTF-8
        JSON。磁盘错误会向上抛（调用方 :func:`learning_captcha_solver` 的
        ``feedback`` 只吞 ``OSError``）。
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        packed = {
            char: [_pack(g) for g in samples]
            for char, samples in self.glyphs.items()
        }
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, json.dumps(packed, ensure_ascii=False).encode("utf-8"))
        finally:
            os.close(fd)
        os.replace(tmp, self.path)

    def __len__(self) -> int:
        """字库里的字形样本总数（所有字符的样本数之和）。"""
        return sum(len(v) for v in self.glyphs.values())

    def add(self, char: str, glyph: list[list[int]]) -> None:
        """把一个字形样本加进字库（每个字符最多 :data:`_MAX_PER_CHAR` 个）。

        空字形或 ``char`` 长度不为 1 时什么都不做；超出上限时丢掉该字符最旧的
        样本。每次加入都会清空匹配缓存 ``_maps``。
        """
        if not glyph or len(char) != 1:
            return
        bucket = self.glyphs.setdefault(char, [])
        bucket.append(glyph)
        if len(bucket) > _MAX_PER_CHAR:
            del bucket[0]
        self._maps.clear()

    def match(self, glyph: list[list[int]]) -> tuple[str, float]:
        """返回 ``(最可能的字符, 距离)``；字库为空时返回 ``("?", 99.0)``。"""
        scored = self.rank(glyph)
        if not scored:
            return "?", 99.0
        return scored[0][1], scored[0][0]

    def rank(self, glyph: list[list[int]]) -> list[tuple[float, str]]:
        """按距离从近到远返回 ``[(距离, 字符), ...]``（每个字符一行）。

        距离取该字符所有样本 × 所有平移增强里的最小值；字形为空或字库为空时
        返回空列表。距离变换结果按 ``(字符, 样本下标, 变体下标)`` 缓存在
        ``_maps`` 里。
        """
        if not glyph or not self.glyphs:
            return []
        query_map = _distance_map(glyph)
        out: list[tuple[float, str]] = []
        for char, samples in self.glyphs.items():
            best = 99.0
            for idx, sample in enumerate(samples):
                for vidx, variant in enumerate(_variants(sample)):
                    key = (char, idx, vidx)
                    dmap = self._maps.get(key)
                    if dmap is None:
                        dmap = self._maps[key] = _distance_map(variant)
                    d = (_chamfer(variant, query_map) + _chamfer(glyph, dmap)) / 2
                    if d < best:
                        best = d
            out.append((best, char))
        out.sort()
        return out


def benchmark(directory: "str | os.PathLike[str]", *, labels=None, ext: str = ".png") -> dict:
    """对目录里已标注的样本做留一法评估（每次用其余样本当字库，逐字比对）。

    Args:
        directory: 图片目录。
        labels: ``{文件名（不含后缀）: 4 字答案}`` 映射；不给则读同目录的
            ``labels.json``。答案长度不是 4 或含 ``?`` 的条目会被跳过。
        ext: 图片后缀；按 ``<stem><ext>``、``cap_<stem><ext>``、``<stem>``
            的先后顺序找图片，找不到就跳过该条目。

    Returns:
        ``{"samples": n, "chars": ok, "total": n*4, "accuracy": float}``；
        没有任何可用样本时 ``total=0``、``accuracy=0.0``。切不出 4 个字形的
        图片不计入 ``samples``。
    """
    directory = Path(directory)
    if labels is None:
        labels_file = directory / "labels.json"
        labels = json.loads(labels_file.read_text(encoding="utf-8"))
    data = []
    for stem, label in sorted(labels.items()):
        if len(label) != 4 or "?" in label:
            continue
        path = None
        for candidate in (f"{stem}{ext}", f"cap_{stem}{ext}", stem):
            if (directory / candidate).exists():
                path = directory / candidate
                break
        if path is None:
            continue
        glyphs = segment_glyphs(path.read_bytes())
        if len(glyphs) == 4:
            data.append((label, glyphs))

    correct = total = 0
    memory_bank = WebCaptchaBank.__new__(WebCaptchaBank)
    for index, (label, glyphs) in enumerate(data):
        memory_bank.glyphs = {}
        memory_bank._maps = {}
        for other, (other_label, other_glyphs) in enumerate(data):
            if other == index:
                continue
            for char, glyph in zip(other_label, other_glyphs):
                memory_bank.add(char, glyph)
        guess = "".join(memory_bank.match(g)[0] for g in glyphs)
        correct += sum(1 for a, b in zip(guess, label) if a == b)
        total += 4
    return {
        "samples": len(data),
        "chars": correct,
        "total": total,
        "accuracy": (correct / total) if total else 0.0,
    }


def _accepts_hint(fn) -> bool:
    """判断一个回调是否接受第二个参数（用来决定要不要传「参考识别结果」提示）。

    用 ``inspect.signature`` 数形参个数（>= 2 即认为接受）；取不到签名时按
    「不接受」处理。
    """
    try:
        import inspect

        return len(inspect.signature(fn).parameters) >= 2
    except (TypeError, ValueError):  # pragma: no cover
        return False


def learning_captcha_solver(
    bank_path: "str | os.PathLike[str] | None" = None,
    *,
    prompt=None,
    out=None,
    max_distance: float = _MAX_DISTANCE,
    min_margin: float = 0.2,
):
    """构造一个「先查字库、没把握就问人」的 web 验证码识别器。

    识别时先 :func:`segment_glyphs` 切 4 个字形，逐个用字库
    :meth:`WebCaptchaBank.rank` 取最近邻：任一字形「没把握」（最近距离
    > ``max_distance``、最近两个不同字符的距离差 < ``min_margin``、字库为空
    或切不出字形）整串就交给 ``prompt``。全部有把握且切出 4 个字符时直接返回。

    Args:
        bank_path: 字库路径，默认 ``~/.gen4399/web_captcha_bank.json``（走
            :class:`WebCaptchaBank`，用默认路径且为空时会回退种子字库）。
        prompt: 人工输入函数 ``(图片字节) -> str``；接受 2 个参数时会以
            ``(image, hint)`` 调用（``hint`` 是「参考：<自动结果>」提示）；
            不给就不问，直接返回自动结果（可能含 ``?``）。
        out: 保留参数，**当前实现未使用**（提示输出由 ``prompt`` 自己决定）。
        max_distance: 最近邻距离超过它就认为「没把握」。
        min_margin: 最近两个不同字符的距离差小于它也算「没把握」（宁可不答）。

    Returns:
        ``solver(image_bytes) -> str``，带两个附加属性：

        * ``solver.feedback(image_bytes, code, accepted)``：``accepted`` 为真、
          ``code`` 长度 4 且能切出 4 个字形时，把这 4 个字形按 ``code`` 逐字
          转大写后写进字库并保存（保存失败只吞 ``OSError``）；
        * ``solver.bank``：本次使用的 :class:`WebCaptchaBank`。
    """
    bank = WebCaptchaBank(bank_path)
    fallback = prompt

    def solver(image: bytes) -> str:
        glyphs = segment_glyphs(image)
        guess = ""
        sure = True
        for glyph in glyphs:
            ranked = bank.rank(glyph)
            if not ranked:
                sure = False
                guess += "?"
                continue
            best_d, best_c = ranked[0]
            other = next((d for d, c in ranked if c != best_c), 99.0)
            if best_d > max_distance or (other - best_d) < min_margin:
                sure = False
            guess += best_c
        if sure and len(guess) == 4 and "?" not in guess:
            return guess
        if fallback is not None:
            hint = f"（自动识别把握不大，参考：{guess}）" if guess else ""
            return fallback(image, hint) if _accepts_hint(fallback) else fallback(image)
        return guess

    def feedback(image: bytes, code: str, accepted: bool) -> None:
        """服务端 ``verifyCode`` 判定通过时，把这 4 段字形连同答案写进字库。

        ``accepted`` 为假、``code`` 长度不是 4、或切不出 4 个字形时什么都不做；
        写入时字符转大写，最后 :meth:`WebCaptchaBank.save` 落盘（``OSError``
        被吞掉，学习失败不影响注册）。
        """
        if not accepted or len(code) != 4:
            return
        glyphs = segment_glyphs(image)
        if len(glyphs) != 4:
            return
        for char, glyph in zip(code, glyphs):
            bank.add(char.upper(), glyph)
        try:
            bank.save()
        except OSError:
            pass

    solver.feedback = feedback  # type: ignore[attr-defined]
    solver.bank = bank  # type: ignore[attr-defined]
    return solver
