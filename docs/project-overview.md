# gen4399 项目全貌与架构说明（3.31.2）

- **对象**：`gen4399` 包（当前 `__version__ = "3.31.2"`），仓库只保留纯 Python 实现；
  运行时要求 Python >= 3.14。
- **内容**：项目定位与边界、仓库地图、模块职责、4399 规则快照、关键数据流、
  工程配置、PII 治理现状与已知限制。
- **事实来源**：当前源码与配置文件（`gen4399/`、`scripts/`、`tests/`、`pyproject.toml`、
  `.github/workflows/`）。文档中的历史抓包/建号记录都明确标注为历史，不代表当前保证；
  本文件不固化测试数量、覆盖率或识别准确率等易变数字。
- **时效**：2026-12-31 工作区快照，规则版本 `4399-2026-11`（核对日 2026-11-07）。

> **历史说明**：项目早期做过 2026-11-07 / 2026-11-08 的抓包与建号记录，部分已写入
> [submit.md](submit.md) / [rules.md](rules.md)，均标注为历史。当前仓库在 2026-12-31
> 移除了其他形态的实现，只保留 Python 包；变更记录见 [CHANGELOG.md](../CHANGELOG.md)。

---

## 1. 一句话定位

gen4399 是一个**零运行时依赖**（只用标准库）的 Python 工具库，围绕「4399 账号注册」
提供：

1. **本地规则引擎**：按 4399 前端校验规则生成/校验密码与用户名，估算熵，批量去重生成；
2. **官方接口封装**：调用 `regFrame.do` 取服务端分配账号、`isExist.do` 查用户名
   可注册性，带重试 / 退避 / 超时预算；
3. **注册表单知识库**：定义 `web` / `unified` 两条注册路径的字段、必填与提交地址，
   并做**提交前本地整表校验**（不联网）；
4. **注册数据编排**：`prepare_registration()` 把「身份信息 → 生成用户名 → 在线查重 →
   生成密码 → 整表校验 → 组装表单字段」串起来；
5. **真实提交**：`submit_registration()` / `gen4399 submit` 支持 `web` 与 `unified`；
   库不会自行提交，但显式调用 API 或运行 submit/batch/make_account 命令即发送注册
   请求（web 用 GET，unified 用 POST）；
6. **协议加密与验证码**：纯标准库实现 CryptoJS 兼容 AES-256-CBC 与 web 页面的
   DES/3DES；内置 60×30 模板识别器、web 150×45 自学习字库，以及人工/外部命令/
   自动回退回调；
7. **运维与复核**：登录换 Cookie、批量编排、账号文件记录/导出/去重/登录复核、
   代理池与随机 UA、运行期配置。

> **核心边界**：库不会自行提交注册；`prepare_registration()` 只准备数据。显式调用
> `submit_registration()`，或运行 `cli` 的 `submit` / `batch` / `make_account.py`，
> 都会直接发送注册请求。图形验证码由调用方回调
> 或库内置识别器处理，仍按协议流程执行，不绕过风控。只应使用本人真实身份。

---

## 2. 项目边界（做什么 / 不做什么）

| 做 | 不做（刻意） |
|---|---|
| 生成合规密码/用户名（可带前后缀、自定义字符集、去重批量） | 不自动提交注册：库不会自行发请求，只有显式调用 `submit_registration()` 或运行 submit/batch/make_account 才发注册请求 |
| 校验密码/用户名并给出机器可读违规码 | 不提供密码「预校验」接口（4399 没有，只有提交时校验） |
| 封装 `regFrame.do` / `isExist.do` 两个公开 GET 接口，以及 `register.do` / `web user/?_c=reg` 提交 | 不自动填写浏览器、不驱动浏览器（无 Selenium 等依赖） |
| 定义两条注册路径的表单字段并做本地整表校验 | 不把身份信息发送到除 4399 官方接口以外的服务器（显式配置代理除外） |
| 从 `姓名\|身份证[\|QQ]` 的 txt 批量读身份、校验、打码、落盘 | 不提供账密「批量注册」以外的自动化调度服务 |
| `unified` 按前端同款 AES 加密敏感字段；`web` 按同款 DES 加密密码（纯标准库） | 不保证 `success` 一定是服务端最终结果，以登录 u.4399.com 为准 |
| 内置 60×30 模板识别器 / web 自学习字库 / 人工与外部命令回调 | 不绕过 4399 的风控；识别失败时返回 `captcha` |
| 登录、批量编排、账号文件运维、代理池 | 不保存 Cookie 值到结果对象；不把密码写进日志/结果 |

**合规声明**：`README.md` / `SECURITY.md` 都声明了「仅限本人真实身份、遵守 4399
用户协议、不要批量注册他人账号」；注册请求不自动重试（web 注册 GET 用 `get_once()`、
unified 注册 POST 单次；限流明确表示未建号时才整体重试）；测试与文档中的身份证号是
合成测试夹具。

---

## 3. 仓库地图

```
gen4399/
├── gen4399/                      # 运行时包（纯标准库）
│   ├── __init__.py               # 公共门面：__version__、46 个 __all__、re-export
│   ├── __main__.py               # python -m gen4399 → cli.main()
│   ├── core.py                   # 生成/校验/熵/异常/长度常量（纯规则，无 IO）
│   ├── identity.py               # 姓名/身份证/QQ 校验 + RegistrationProfile + txt 读取
│   ├── forms.py                  # web/unified 表单定义 + 整表校验 + 字段组装
│   ├── registration.py           # prepare_registration() + RegistrationBundle
│   ├── cli.py                    # 命令行（legacy flag + 子命令两种模式）
│   ├── batch.py                  # run_batch() 批量注册编排
│   ├── login.py                  # login() 账号密码换 Cookie
│   ├── account.py                # 账号记录：落盘/读取/去重/导出/统计/登录复核
│   ├── config.py                 # configure() / current_config()
│   ├── constants.py              # 常量再出口（规则/端点/字段策略）
│   ├── transport.py              # TransportOptions / build_transport()
│   ├── proxy.py                  # ProxyPool / ProxyError / normalize_proxy()
│   ├── ua.py                     # random_user_agent()
│   ├── captcha.py                # 验证码回调公开命名空间
│   ├── captcha_web.py            # web 150×45 自学习识别器（骨架 + chamfer + 字库）
│   ├── _captcha.py               # 回调解算器工厂、人工/外部命令/自动/模板
│   ├── _captcha_matcher.py       # unified 60×30 模板匹配（移植自 MIT 上游）
│   ├── _captcha_templates.py     # 25 个手扣字形模板（vendored，MIT）
│   ├── _web_captcha_seed.json    # web 字库种子（29 字符 / 414 字形）
│   ├── _aes.py                   # CryptoJS 兼容 AES-256-CBC（纯标准库）
│   ├── _des.py                   # web 路径 DES/3DES encode_4399（纯标准库）
│   ├── _rules.py                 # 规则快照版本/日期/来源/关键字
│   ├── _width.py                 # CJK 终端显示宽度与 pad()
│   ├── _submit_types.py          # SubmitResult / SubmitError / 脱敏工具
│   ├── _submit_classify.py       # 提交响应分类器
│   ├── submit/                   # 提交流程包
│   │   ├── __init__.py           # 常量 + _build_payload + submit_registration 编排
│   │   ├── web.py                # web 路径（DES + JSONP + 验证码重提交）
│   │   ├── unified.py            # unified 路径（AES + 表单页 + 验证码重提交）
│   │   └── _common.py            # 账号复核 / 登录 Cookie 名 / 参数校验 / 验证码反馈
│   ├── remote/                   # 远程接口层
│   │   ├── __init__.py           # 再导出
│   │   ├── _http.py              # 传输层：urllib / RetryPolicy / 错误 / HTML 解析 / 会话 / POST
│   │   └── _api.py               # 业务层：取号 / 查重 / 批量 / Account
│   └── py.typed                  # 类型标记
├── tests/                        # 测试用例（unittest 为主；test_properties.py 依赖 pytest/hypothesis）
├── scripts/
│   ├── make_account.py           # 跑一次拿一个账号（调用即提交）
│   └── verify_rules.py           # 规则页面关键字冒烟检查（GET）
├── docs/
│   ├── rules.md                  # 规则快照 + 复核 + 提交协议摘要
│   ├── submit.md                 # web/unified 提交协议、字段、加密、验证码
│   ├── faq.md                    # 常见问题
│   ├── project-overview.md       # 本文件
│   └── notes/                    # 早期自审记录（历史）
├── .github/workflows/ci.yml      # 3.14 矩阵 × ruff / mypy / pytest / coverage / doctest / build
├── .github/workflows/python.yml  # 3.14 测试 + 离线自检
├── pyproject.toml                # 版本单一来源、依赖与工具配置
├── README.md / CHANGELOG.md / SECURITY.md / CONTRIBUTING.md / LICENSE
└── （本地，不入库）accounts.json / sfz.txt / registration-response-*.html 等
```

依赖方向（实际 import，单向）：

```
cli / __main__
      │
 __init__.py（门面）
      │
registration ──→ forms ──→ identity ──→ core
      │            └──────→ core
      │
      ├──→ remote._api ──→ remote._http ──→ core
      │
      └──→ submit.* ──→ _aes / _des / _captcha / registration / remote._http / transport

captcha ──→ _captcha / captcha_web
batch ──→ account / registration / submit / login
account ──→ registration / submit
transport ──→ proxy / ua / remote._http
login ──→ _aes / remote
constants ──→ core / remote / submit / _rules
config ──→ submit
```

分层要点：`core` 是纯函数层（无 IO、无网络、无全局状态）；`identity` / `forms`
是领域知识层；`remote` 拆成传输/业务两层；`registration` 只做编排；`submit` 是
提交用例层；`cli` 只做参数翻译与输出；`__init__` 只做门面。

---

## 4. 领域规则：4399 注册规则快照

`RULES_VERSION = "4399-2026-11"`，核对日 `2026-11-07`。

| 项 | 规则 | 实现位置 |
|---|---|---|
| 密码 | 长度 6~20；仅 ASCII 字母数字；不能纯数字/纯小写/纯大写；区分大小写 | `core.validate()` |
| 用户名 | 长度 6~20；仅 ASCII 字母数字；允许纯数字 | `core.validate_username()` |
| 真实姓名 | 2~30 位中文（含 `·`/`•`），或英文姓名（空格分隔） | `identity.validate_realname()` |
| 身份证 | 18 位；生日 1850~2050 且日历合法；GB 11643 加权校验码；拒绝 15 位 | `identity.validate_idcard()` |
| QQ | 选填；4~11 位数字；空串合法；校验前 strip | `identity.validate_qq()` |

规则来源：4399 前端 `validation.js` 的 `CheakPWD()` / `CheakUsername()` /
`CheckRealname()` / `__checkIdcard()`（4399 自己的拼写是 `Cheak`），以及注册页提示。
**不是官方文档**——`docs/rules.md` 记录「可能随时过期」并给出复核流程。
`scripts/verify_rules.py` 只做关键词 GET 冒烟检查，不做结构校验。

两条注册路径的表单定义（`forms.py`）：

| | `web` | `unified` |
|---|---|---|
| 注册页 | `https://web.4399.com/user/reg.php` | `https://u.4399.com/register.html` |
| 提交地址 | `GET /user/?_c=reg`（JSONP；字段在 query） | `POST /ptlogin/register.do` |
| 表单定义字段数 | 8 | 15 |
| 实际提交字段数 | 8（不含 `chk_code`） | 历史抓包字段集下 21（不实名）/ 23（默认含实名），以服务端 hidden 为准 |
| 字段组装 | `build_registration_fields()` | 同左 |

> `Forms` 的字段定义包含 `agree` / `reg_eula_agree` 等页面控件；实际注册请求 payload
> 由 `submit/web.py` 与 `submit/__init__.py::_build_payload()` 各自组装，二者字段集
> 不完全相同。`RegistrationBundle.fields` 是表单字段集合（`build_registration_fields()`），
> 不是注册请求 payload；`SubmitResult.field_names` 才是实际提交字段名。

---

## 5. 模块逐个解剖

### 5.1 `core.py` —— 纯规则引擎

- 常量：`CHARSET` 62（`a-zA-Z0-9`）；密码 6~20、默认 16；`USERNAME_CHARSET` 36
  （小写 + 数字）；用户名 6~20、默认 12。
- 异常族：`Gen4399Error` → `InvalidLengthError` / `InvalidFixedPartError`
  （→ `InvalidPrefixError` / `InvalidSuffixError`）/ `GenerationError`；
  `InvalidLengthError` 等同时继承 `ValueError`。
- 校验：`validate()` **不短路**，按 length → charset → all_digits → all_lower →
  all_upper 收集全部违规；`Violation` 是 frozen dataclass，`code` 用 `Literal`
  约束（length/charset/all_digits/all_lower/all_upper）。
- 生成：拒绝采样——`prefix + random_len × secrets.choice(charset) + suffix`，
  随机部分必须 ≥1 位；prefix/suffix 只允许 ASCII 字母数字且计入总长度；
  `max_attempts` 防死循环。用户名候选本身就合规，其重试循环实际很难触发。
- 批量：`generate_many(unique=True)` / `generate_usernames(unique=True)` 用
  `max_tries = max(100, count * 20)`；不做可用空间预估，空间不足时抛
  `GenerationError`。
- 熵：`entropy_bits() = (length - prefix_length - suffix_length) * log2(charset_size)`；
  不校验 6~20，不建模拒绝采样。
- 使用 `secrets.choice`（CSPRNG）。

### 5.2 `identity.py` —— 身份信息与 txt 批量

- `RegistrationProfile`（frozen dataclass）：`realname / idcard / qq`；
  `errors()` / `is_valid()` / `require_valid()`（抛 `InvalidProfileError`）/
  `masked_idcard()`（前 6 后 4）/ `masked()`（姓名、身份证、QQ 打码）。
- 身份证：GB 11643 加权因子 + `10X98765432` 映射；生日 1850~2050 且闰年正确；
  小写 `x` 先 `upper()` 接受。
- `parse_profile_line`：`姓名|身份证号[|QQ]`，支持全角 `｜`、行首 BOM、两侧空白；
  空行/`#` 注释行报错；列数必须 2~3；错误消息带行号（格式错误时可能带原始行文本）。
- `load_profiles`：默认 `utf-8-sig`；`path="-"` 读 stdin；自动识别首行表头
  （`姓名|身份证号` 等）；默认按身份证号去重；`errors="skip"` 跳坏行；
  POSIX 下文件权限过宽（`& 0o077`）发 `chmod 600` 警告；全部无效行抛
  `InvalidProfileError`。
- `load_profiles_auto`：未指定编码时先 UTF-8-SIG，失败回退 GB18030；stdin 不回退。
- 风险点（源码核对）：`_REALNAME_RE` 英文分支的 `.{2,30}` 过宽；`.isdigit()` +
  `int()` 接受全角数字；格式错误消息可能带出原始行内容。

### 5.3 `forms.py` —— 表单知识库 + 本地整表校验

- `FormField`（name/label/required/kind/maxlength/note）、`RegistrationForm`
  （path/title/url/submit_url/fields）、`FormCheckResult`（ok/errors/warnings，
  `__bool__`、`messages()`）。
- `FORMS = MappingProxyType({...})` 只读；`get_form()` 未知路径抛 `ValueError`。
- `check_registration_form()`：纯本地不联网；用户名套 `validate_username`，密码套
  `validate`，确认密码做字符串比较，姓名/身份证/QQ 套 identity 校验；支持
  `profile=` 回填（只在显式参数为 `None` 时回填，显式 `""` 会覆盖）；unified 恒定加
  一条「服务端要求 6~20」警告。**不检查 `FormField.required`**（例如 `agree` 不会被
  检查）。
- `build_registration_fields()`：按表单字段顺序组装 `{参数名: 值}`，硬编码常量
  （cid=3000、agree=on、regMode=reg_normal、appId=u4399、level=4 等）；**只组装
  不校验**，确认密码不一致也照填。

### 5.4 `registration.py` —— 编排层

`prepare_registration(profile, *, path="web", username=None, username_length=12,
password_length=16, prefix="", suffix="", verify_username=True, app_id="u4399",
timeout=10.0, retry_delay=0.0, retry_policy=None, transport=None)`：

1. `get_form(path)`（未知路径先抛 `ValueError`）→ 校验 profile 类型 → 拒绝
   「显式 username + 前后缀」组合；
2. `profile.require_valid()`（不合规先抛，**不发网络**）；
3. 用户名：显式 + verify → `check_username`；自动 + verify →
   `generate_available_username`；自动 + 离线 → `generate_username`；
4. 密码：**永远本地生成**（4399 没有密码预校验接口）；
5. 整表校验（数据应必然合规）；
6. 组装字段 → warnings（未查重提示 + 「用 https 打开」提示）→ 返回
   `RegistrationBundle`。

`RegistrationBundle`：frozen、可 hash（fields 用 `frozenset`）、`fields` 是
`MappingProxyType` 只读；`repr` 遮 password/idcard/姓名/QQ；
`masked_fields()` / `to_dict(include_secrets=True)` / `save(path, show_pii=False,
mode=0o600)` / `as_text(show_pii=False)`。
`to_dict()` 默认 `include_secrets=True`；需要打码必须显式传 `False`。

### 5.5 `remote/` —— 官方接口封装

- **传输层 `_http.py`**：标准库 `urllib.request`；默认 UA/Referer/Accept-Language；
  默认 10 秒超时；响应最多读 512 KiB（静默截断）、`utf-8 errors="replace"`。
- `RemoteSession`（`RemoteSession` + `HTTPCookieProcessor(CookieJar)`）把 GET/POST
  串在同一会话；`cookies` 属性返回 `name -> value` 快照。**普通 GET 按 `RetryPolicy`
  重试，POST 永远单次**（失败直接抛 `Remote*Error`，防重复注册）；web 的注册 GET 走
  `get_once()`，同样只尝试一次。
- `HttpResponse(status/url/headers/body/raw/is_binary)`；
  `parse_registration_form(html) -> RegFormSnapshot`（`<form action>`、全部 hidden
  域、`sec`、`j-username` 预填、`inputCaptcha` 探测；容忍属性顺序/单双引号/跨行/
  HTML 实体，解析不到 `<form>` 抛 `RemoteParseError`）。
- `RetryPolicy`（frozen）：`attempts/base_delay/max_delay/total_deadline/
  respect_retry_after`；指数退避 + ±25% 抖动 + 封顶（封顶在抖动前）+ 优先
  `Retry-After`；`total_deadline` 只在两次尝试之间检查。
- 重试类别：超时、网络错误、5xx、429；其它 4xx（含 408）不重试。
- 错误族：`RemoteError`（带 `.url`）、`RemoteTimeoutError`、`RemoteHTTPError`
  （带 `.status/.retry_after`）、`RemoteParseError`。
- `DEFAULT_RETRY_POLICY`：attempts=3、base_delay=0.5、max_delay=10；
  `DEFAULT_FETCH_RETRY_POLICY` / `DEFAULT_CHECK_RETRY_POLICY`：attempts=2、
  base_delay=0.5、max_delay=2。
- **业务层 `_api.py`**：
  - `fetch_suggested_username(...)`：GET `regFrame.do` → 解析
    `<input id="j-username" value="...">` → 可选 `check_username` 查重 → 外层最多
    `retries=4` 次，退避从 `retry_delay=5.0` 起指数递增（单次封顶 60s，±25% 抖动）；
    `fallback_to_local` 可降级本地生成。
  - `check_username(username, validate_input=False)`：GET `isExist.do`，响应分类
    `available`（body `"0"`）/`taken`/`invalid`；空或 HTML 响应 → 抛
    `RemoteParseError`；`validate_input=True` 时明显非法名直接本地拦截不发请求。
  - `generate_available_username()`：本地生成 + 服务端确认（默认 `max_attempts=20`）；
    `generate_account()`：账号+密码，显式 username 也会本地校验；`Account` 同理
    frozen + repr 遮密码 + `to_dict/save`。
  - `fetch_suggested_usernames(count, unique=True, with_availability=...)`：
    `unique=True` 时最多尝试 `count*3` 次，凑不满抛 `RemoteError`；
    `with_availability=True` 返回 `UsernameAvailability` 列表，**可能包含 taken 项**。

### 5.6 `_aes.py` + `_des.py` + `submit/` + 验证码模块

- **`_aes.py`**：与 4399 前端 CryptoJS 互操作的 AES 实现，纯标准库
  （`hashlib.md5` + 自实现 AES-256-CBC）。`PASSPHRASE = "lzYW5qaXVqa"`，
  `SALT_LEN = 8`。`encrypt_aes()`：UTF-8 → 随机 8 字节 salt →
  `EVP_BytesToKey(MD5)` → AES-256-CBC + PKCS#7 →
  `Base64("Salted__" + salt + ct)`；`decrypt_aes()` 用于互操作验证。
  **不提供机密性保护**。
- **`_des.py`**：4399 web 注册页 `action.js` 的 `encode_4399()` 复刻，纯标准库
  （自实现 DES + 3DES-EDE + ECB + 零填充）。`encode_4399(value, key)`：
  `encodeURIComponent(value)` → NUL 补齐到 8 字节倍数 → `key ≤8` 用 DES / `>8`
  用 3DES-EDE（截断/补齐到 24）→ `"0x"+hex`；`DesError(Gen4399Error)`。
- **`submit/__init__.py`**：提交用例编排。
  - `submit_registration(bundle, *, app_id="u4399", level=4, timeout=10.0,
    retry_policy=None, on_response=None, captcha=None,
    captcha_attempts=3, verify=True, transport=None, throttle_retries=1,
    throttle_backoff=20.0) -> SubmitResult`；调用即提交；路径不合法抛 `SubmitError`。
  - 常量：`ENCRYPTED_FIELDS = ("password","passwordveri","realname","idcard")`；
    `UNIFIED_DROP_FIELDS`（13 个）；`UNIFIED_SEND_REALNAME = True`；
    `WEB_REG_API` / `WEB_VALIDATE_USER_API` / `WEB_CHECK_USER_API` /
    `WEB_CAPTCHA_API` / `WEB_VERIFY_CODE_API` / `WEB_REG_PAGE_URL` /
    `UNIFIED_CAPTCHA_API` / `VERIFY_URL`。
  - `_build_payload()`：以 hidden 为基线 → 剔除 13 个字段 → 覆盖
    `username/password/passwordveri`（默认再加 `realname/idcard`）→ 写
    `appId/level/sec`（`regMode` 缺失时补）；`sec=="1"` 时按 `ENCRYPTED_FIELDS`
    顺序加密实际存在的字段。
  - **限流**：`submit_registration` 对 `kind="throttled"` 做整体退避重试
    （`throttle_retries+1` 次尝试，`throttle_backoff * 2**attempt`）。注册请求本身
    不自动重试（web 注册 GET 用 `get_once()`，unified 注册 POST 单次）。
- **`submit/web.py`**：GET `reg.php` → GET `_c=reg&_a=checkUser&type=user`
  做提交前用户名校验（`state=false` 返回 `kind="rejected"`、`endpoint` 为校验接口）
  → GET `_c=login&_a=checkUser` 取 key → `encode_4399()` 加密两个密码字段 →
  GET `user/?_c=reg&jsoncallback=<cb>&<query>`（JSONP，字段在 query）→ 判定；
  `code=200` 且传了 `captcha` 时循环「取图 → 识别 → verifyCode → **重新取
  encryptCode、重新加密** → 带 `chk_code` GET 重提交」，最多 `captcha_attempts`
  轮；识别空串跳过 verifyCode。成功后 `verify=True` 时用同会话复核账号。
- **`submit/unified.py`**：GET regFrame → 解析表单 → 过滤 hidden → 组装/加密 →
  POST `form.action` → 判定；响应页带 `captchaId` 时按上文流程取图、识别、带
  `inputCaptcha`（回退 `fCaptcha`）重提交；成功后复核账号。
- **`_submit_types.py`**：`SubmitResult`（ok/kind/message/username/path/app_id/
  endpoint/http_status/final_url/encrypted_fields/login_cookies/field_names/
  captcha_attempts/verified/proxy/elapsed）、`SubmitError`、结果工厂、
  脱敏/文本工具、`mask_proxy()`。
- **`_submit_classify.py`**：`_classify_response()`（unified）与
  `_classify_web_response()`（web）、`_parse_jsonp()`。
- **`_captcha.py`**：`CaptchaSolver = Callable[[bytes], str]`、
  `CaptchaSolverError`、`prompt_captcha_solver()`、`command_captcha_solver()`、
  `auto_captcha_solver()`、`matcher_captcha_solver()`、`save_captcha_images()`、
  `make_solver()`。
- **`_captcha_matcher.py` / `_captcha_templates.py`**：60×30 模板匹配，25 个手扣
  字形模板（vendored，MIT）；需要本机 ImageMagick 解码。
- **`captcha_web.py`**：web 150×45 自学习识别器。字形先 Zhang-Suen 细化 +
  24×32 归一化，再用 chamfer 距离最近邻（含 ±1 平移增强）；`WebCaptchaBank`
  每个字符最多 12 个样本；默认字库 `~/.gen4399/web_captcha_bank.json`；
  种子 `_web_captcha_seed.json` 实际为 **29 个字符 / 414 个字形**；
  `learning_captcha_solver()` 在把握不足时可调用 `prompt` 回调，`feedback()`
  在 web verifyCode 通过后回填字库。用户字库不存在时 `WebCaptchaBank()` 会把种子
  读进内存作为初始样本，但 `path` 仍指向用户字库，`save()`/`feedback()` 写用户
  字库而不是包内 `_web_captcha_seed.json`；自定义 `bank_path` 不存在时不会自动
  加载种子。
- **`captcha.py`**：验证码回调公开命名空间（包含 `learning_captcha_solver`、
  `WebCaptchaBank`、`segment_glyphs`、`benchmark` 等）。

> 当前 `gen4399/__init__.py` 顶层导出了 `CaptchaSolver` / `CaptchaSolverError` /
> `prompt_captcha_solver` / `command_captcha_solver` / `auto_captcha_solver` /
> `matcher_captcha_solver` / `save_captcha_images` / `make_solver`；
> `learning_captcha_solver` 等需要从 `gen4399.captcha` 导入。
> `UNIFIED_DROP_FIELDS` / `UNIFIED_SEND_REALNAME` 从 `gen4399.submit` 或
> `gen4399.constants` 导入，不在顶层 `__all__` 中。

### 5.7 `cli.py` —— 双模式 CLI

- **入口 `main()`**：仅当 `argv[0]` 是子命令名时走子命令 parser，否则走 legacy
  parser；最后按固定优先级 dispatch。
- **legacy flag 模式**：`-n/-c/-p/-s/-u/--check/--check-username/--fetch-username/
  --verify/--account/--no-verify/--offline/--check-available/--form-fields/
  --check-form/--form-path/--realname/--idcard/--qq/--profile-file/
  --profile-encoding/--build-form/--prepare/--submit/--app-id/--level/
  --show-pii/--entropy/--timeout/--retries/--retry-delay/--max-total-timeout/
  --min-interval/--output/--json/-v/-V/--rules-version`，全部在同一个 parser 里
  （**无互斥检查**，多命令同时给时按优先级静默取第一个）。
  旧版 `--submit` 调用即真实提交；`--prepare` 仍只准备。
- **子命令模式**：`generate / check / account / fetch / login / available /
  form fields|check|build / batch / captcha label|fetch|bench|solve / accounts
  list|stats|export|check|dedupe / submit / prepare / profile check / rules /
  version`；共享 helper 加 `--timeout/--retries/--retry-delay/--max-total-timeout/
  --min-interval`、`--json/--output`、身份 opts、传输/验证码 opts。
- **默认路径**：`submit` 子命令、`batch`、`make_account.py` 默认 `unified`；
  legacy `--submit`、`--prepare`、`form fields/check/build` 的路径默认 `web`；
  `prepare_registration()` 默认 `web`。
- **身份来源**：`--profile-file` / `--realname + --idcard`；两者都没给（且无
  `--qq`）时默认读取当前目录 `sfz.txt`；`profile check` 的 `--profile-file` 也可选。
  编码默认 UTF-8-SIG，解码失败自动回退 GB18030（stdin 不回退）；`sfz.txt` /
  `accounts.json` 在 `.gitignore`。
- **退出码约定**：**0** 成功；**1** 校验失败/注册被拒/未知/验证码/
  限流；**2** 参数、网络或配置错误。
- **输出**：文本（`OK:`/`FAIL:`/`错误：`/`# 提示:`）与 `--json`；
  `--output DIR` 写 0600 JSON（`bundle-XX.json` / `account-XX.json` /
  `generated.json` / `submit.json` / `login.json` / `batch.json` 等；
  legacy `check`/`check-form`/`form-fields` 不写）。
- **CLI 接线**：`batch` 的 `--output-file` 传给 `run_batch(output=...)`；
  `--offline` 传给 `run_batch(verify_username=False)`；`batch` 调用即提交；
  `--output DIR` 写 `batch.json`。`accounts check`/`captcha fetch` 读取
  `--timeout/--retries` 等重试参数；`accounts` 五个二级命令都支持 `--json`。
  `accounts dedupe` 总是原地重写，`--json` 输出
  `{before, after, removed}`。
  `--min-interval` 只在 `prepare`/`submit`/`account` 与生成用户名且带 `--verify`
  的 `generate` 中 sleep。子命令模式的 `-v/--verbose` 仍不可用：`argv[0]` 不是
  子命令名时会走 legacy parser，而写在子命令后又不被识别。

### 5.8 其余

- `batch.py`：`BatchItem`（index/username/kind/ok/message/elapsed）、`BatchSummary`
  （items/skipped/aborted/elapsed；total/success/failed/by_kind()/to_dict()）、
  `run_batch()`。身份顺序不变、不随机打乱；只有传 `output` 才按
  `idcard_hash` + `ok` 判断跳过；`success`/`unknown` 立即追加；`max_failures` 为
  连续失败阈值；`verify_login` 在成功后登录复核（失败标 `login_failed`）；每个身份
  都会真实提交，身份之间的等待按 `interval + U(0, jitter)` 计算。
- `account.py`：`account_record()`（含明文密码、`idcard_hash`、`idcard_masked` 等）、
  `load_accounts()`、`append_account()`（原子写 + 0600）、`dedupe_accounts()`、
  `accounts_to_csv()` / `accounts_to_jsonl()`、`account_stats()`、
  `check_accounts()`（逐条登录，默认 delay=0；CLI 默认 3 秒）、
  `apply_check_results()`（成功标 `success`，明确「用户不存在/密码错误」标 `dead`）。
- `login.py`：`login()`、`LoginResult`、`LOGIN_URL`；POST 单次，返回 Cookie 名。
- `transport.py` / `proxy.py` / `ua.py`：`TransportOptions`（timeout/proxy/
  proxy_pool/random_user_agent/retry_policy/sticky/verify_proxy/verify_url）、
  `ProxyPool`（round-robin/random，线程安全）、`normalize_proxy()`、
  `random_user_agent()`。
- `config.py`：`configure()` / `current_config()`（当前只有
  `unified_send_realname` 一个开关；直接改 `submit` 模块属性也有效）。
- `constants.py`：规则/长度/端点/字段策略的集中出口。
- `_rules.py`：`RULES_VERSION` / `RULES_CHECKED_AT` / `RULES_SOURCES` /
  `RULE_KEYWORDS`。
- `_width.py`：`display_width()`（EAW W/F 记 2 列）+ `pad()`，用于 CJK 表格对齐。
- `scripts/verify_rules.py`：GET 3 个规则页面（最多 2 MiB，超时 15s），检查 4 个
  关键字；退出码 0/1/2。**只 GET，不提交**。
- `scripts/make_account.py`：见 README；默认 `--form-path unified` /
  `--profile-file sfz.txt` / `--output accounts.json`；无效行默认跳过，`--strict`
  报错；支持验证码/代理/`--diagnose`/`--verify-login`。

---

## 6. 关键数据流

### 6.1 `prepare_registration` 端到端

```
RegistrationProfile(realname, idcard, qq)
        │  require_valid()
        ▼
 [username] ──显式──────────────────────────┐
        │                                   │
        ├─ verify=True → check_username() ───┤ 不可用 → RegistrationError
        │                                   │
        └─ 自动 ─ verify=True → generate_available_username()
                 └ verify=False → generate_username()
        ▼
 [password] = generate(length=16)           # 本地，无远程校验
        ▼
 check_registration_form(username, password, profile)   # 本地整表校验
        ▼
 build_registration_fields(...)             # 表单字段组装（不提交）
        ▼
 RegistrationBundle(path,url,username,password,profile,fields,warnings)
        │
        ├── as_text()           # 照着填的清单（默认遮身份证/密码/姓名/QQ）
        ├── to_dict()/save()    # JSON（save 默认打码 + 0600；to_dict 默认含明文）
        ├── submit_registration(bundle)   # 显式提交（调用即发注册请求）
        └── 或用户自己打开 bundle.url 在浏览器手动提交
```

### 6.2 `submit_registration` 提交流程

```
submit_registration(bundle)
        │  _validate_args: bundle.path ∈ {web, unified}
        ├── path == "unified" ──────────────────────────────────────────┐
        │                                                              │
        │  RemoteSession (CookieJar, GET 重试)                          │
        │   ├─ GET regFrame.do?appId=...&level=...&v=<ms>              │
        │   ├─ parse_registration_form(html)                            │
        │   │    └─ <form action> / hidden{...} / sec / j-username      │
        │   ├─ _build_payload(bundle, form, appId, level)               │
        │   │    ├─ 剔除 UNIFIED_DROP_FIELDS（13 个）                  │
        │   │    ├─ 写入 username/password/passwordveri/appId/level/sec│
        │   │    └─ 默认写入 realname/idcard（UNIFIED_SEND_REALNAME）   │
        │   ├─ sec=="1" ? encrypt_aes(实际存在的 ENCRYPTED_FIELDS)      │
        │   └─ POST form.action（register.do，单次不重试）             │
        │        └─ _classify_response: isAutoRegSuccess → Msg →       │
        │           登录 Cookie → 验证码 → 跳转 → 限流 → info_page →   │
        │           unknown；若响应带 captchaId，按 2.6 流程重提交     │
        │        └─ 成功且 verify=True：同会话 GET u.4399.com 复核      │
        └── path == "web" ──────────────────────────────────────────────┤
             RemoteSession (CookieJar)                                  │
              ├─ GET user/reg.php（RemoteError 忽略）                            │
              ├─ GET user/?_c=reg&_a=checkUser&type=user&user=<登录名>   │
              │    └─ state=false → SubmitResult(kind="rejected",       │
              │       endpoint=校验接口, field_names=(), encrypted=())  │
              ├─ GET user/?_c=login&_a=checkUser&user=<登录名>          │
              │    └─ JSONP {state,data}，data = encryptCode            │
              ├─ _build_web_payload:                                    │
              │    encode_4399(password, code) → login_password/         │
              │    relogin_pwd；cid=3000/qq/true_name/sfz/encrypt=1    │
              ├─ GET user/?_c=reg&jsoncallback=<cb>&<query>             │
              │    （字段全在 query；_web_get_reg 用 get_once 单次）     │
              │    └─ _classify_web_response: state → code 200/360 →  │
              │       限流 msg → 其它 msg → 登录 Cookie → unknown      │
              ├─ code=200 且给了 captcha 回调（最多 N 轮）：             │
              │   取图 /util/?_c=code&t=reg → captcha(bytes) →         │
              │   verifyCode（state=true 才继续）→ 重新 GET checkUser  │
              │   取 encryptCode → 重新 encode_4399 → GET 重提交      │
              │   user/?_c=reg&…&chk_code=<code> → success             │
              └─ 成功且 verify=True：同会话 GET u.4399.com 复核          │
        ▲
        └── 外层限流退避：kind=="throttled" 时按 throttle_retries 整体重跑
```

### 6.3 一次远程查询的内部链路

```
check_username(name)
  → _http_get(IS_EXIST_URL?username=...&appId=...&regMode=reg_normal)
      → _http_get_once: urllib.request.urlopen(req, timeout=10)
          → HTTPError/URLError/socket.timeout 映射为 Remote*Error
      → 失败按 RetryPolicy 重试（指数退避+抖动，优先 Retry-After，可带总预算）
  → _classify_availability(body): "0"→available / 关键词→invalid / 空或HTML→unknown
      unknown → 抛 RemoteParseError
  → UsernameAvailability(username, available, kind, message)
```

---

## 7. 工程质量配置

- `pyproject.toml`：版本动态读取 `gen4399.__version__`；`requires-python >= 3.14`；
  零运行时依赖；`dev` extra 包含 pytest / pytest-cov / coverage / ruff / mypy /
  hypothesis / build / twine；`[tool.coverage.run] branch=true`、
  `[tool.coverage.report] fail_under = 90`；ruff 规则 `E4/E7/E9/F`；
  mypy `check_untyped_defs/no_implicit_optional/warn_redundant_casts`。
- `.github/workflows/ci.yml`：Python 3.14 矩阵；ruff 硬门禁；mypy
  `continue-on-error`；pytest；`coverage run --branch -m pytest` +
  `coverage report`；`pytest --doctest-modules gen4399`；`build` + `twine check`。
- `.github/workflows/python.yml`：Python 3.14；安装包与 pytest/hypothesis；
  pytest；离线自检（`--version`、生成、校验、`len(gen4399.__all__)`）。
- `.pre-commit-config.yaml`：ruff、ruff-format、trailing-whitespace、
  end-of-file-fixer、check-yaml、check-toml、check-added-large-files。
- **不固化数字**：测试数量、覆盖率、验证码识别准确率都随代码/环境变化，本文不写；
  以你实际运行命令的输出为准。
- 测试风格：以 `unittest.TestCase` + `unittest.mock` 为主；`tests/test_properties.py`
  依赖 pytest/hypothesis（当前环境未安装 pytest 时，运行 unittest 会因导入该文件
  报 `ModuleNotFoundError`，这是测试环境的预期现象）。
- 测试不联网（HTTP 均打桩）。

---

## 8. 安全与 PII 治理（设计 vs 实际）

设计意图：**默认打码、不写日志、落盘 0600、库不自动提交注册（提交必须显式触发）**。

实际做到：

- `Account` / `RegistrationBundle` / `SubmitResult` / `LoginResult` 的 `repr`
  遮蔽密码、身份证、Cookie 值等敏感字段；
- `prepare` / `form build` 默认遮身份证、密码、姓名、QQ/email；`--show-pii` 才显明文
  （会打印警告）；
- `--output`、`bundle.save()`、`account.save()`、`append_account()`、
  `_write_private()`、验证码图片、`--diagnose` 响应文件均使用 0600；
- 身份文件权限过宽会 `UserWarning`；远程日志只记录去 query 的 URL（`_safe_url`）；
- `_redact_text()` 把响应/消息里的密码、身份证、姓名替换为 `***`；
- `SubmitResult` 只含 Cookie 名字与字段名字，`final_url` 去掉 query/fragment，
  `proxy` 打码；`to_dict()` 可安全落盘；
- 真实提交（显式调用 `submit_registration()` 或运行 submit/batch/make_account）才会
  发送姓名/身份证与注册请求；`prepare_registration()` 只准备、不发送；
- `web` 的注册请求是 GET，`true_name`/`sfz`（以及 `login_name`、`qq`）会出现在 URL
  query 中，可能被服务端/代理日志记录；`final_url` 和日志工具去掉 query 只能约束
  本库的结果对象，不能消除对端日志风险。`unified` 的实名仍在 POST body 内（AES）；
- 真实提交的 PII 只发往 4399 官方端点（除非显式配置代理）；`sec=1` 时先经前端
  同款 AES 加密——但口令公开，**不构成机密性保护**；
- `--account` 与 `scripts/make_account.py` 会输出/保存明文密码（这是它们的设计
  目的，文件 0600）。

源码核对的打码缺口（写日志/贴图前请自行处理）：

- `RegistrationBundle` 的 `to_dict()` 默认 `include_secrets=True`（打码需显式传
  `False`）；`username` 始终明文；
- `profile check --json` 输出明文 `realname`/`qq`（身份证是打码的）；
- `--account` 默认把密码打到 stdout，`--json`/`--output` 也含明文；`Account.to_dict()`
  无打码选项；
- `scripts/make_account.py` 成功/unknown 时打印密码，`--json` 含
  `password`，并写入 `accounts.json`（0600）；
- `parse_profile_line` 的格式错误消息可能带原始行文本（可能含身份证号）；
- `RegistrationBundle.to_dict()` 的默认值是 `include_secrets=True`；
- `Account.save()` / `make_account` 的账号文件含明文密码（0600）；
- 所有 `save()` 多为「先创建文件 → 再 chmod 0600」，存在短暂权限窗口；`append_account`
  使用临时文件 + `os.replace`，但创建时权限已指定 0600。

---

## 9. 演进史与自审记录

| 版本 | 概要 |
|---|---|
| 1.8.1 | 初始基线：生成/校验、远程、表单、prepare、CLI |
| 1.9.0 | 结构化的远程结果、HTML 解析健壮性、批量凑满、CLI 异常兜底、QQ strip、Bundle 只读、repr 打码；License/CI/CHANGELOG/类型 |
| 1.10.0 | 身份文件 `load_profiles/parse_profile_line` + CLI `--profile-file` 批量 |
| 2.0.0 | 子命令 CLI + 全局增强、`RetryPolicy`、类型收紧、模块拆分、规则版本 + verify_rules、property 测试、CI、SECURITY/CONTRIBUTING/pre-commit、`requires-python>=3.10` |
| 2.1.0 | unified 真实提交；`_aes.py`；`RemoteSession` + `parse_registration_form()`；`docs/submit.md` |
| 2.2.0 | web 路径提交；`_des.py`；`submit --form-path`；默认 `./sfz.txt` |
| 2.3.0 | web 图形验证码流程；`SubmitResult.captcha_attempts`；`_captcha.py` |
| 2.4.0 | unified 剔除隐藏域修复 + `UNIFIED_DROP_FIELDS` / `UNIFIED_SEND_REALNAME` |
| 2.5.0 | 注册后复核 `verified`；`throttled` 识别；`--captcha-auto` |
| 2.6.0 | 内置 60×30 模板识别器；`auto_captcha_solver()` 改为模板 → OCR → 人工 |
| 2.7.0 | 代理池 / 随机 User-Agent / `TransportOptions` |
| 2.8.0 | 粘性代理；`gen4399.account` 账号记录；`SubmitResult.proxy` |
| 2.9.0 | 顶层 `__all__` 收敛（后续版本又增加了导出；当前为 46 个） |
| 2.10.0 | `login()` / `LoginResult`；限流自动退避；代理健康检查 |
| 3.0.0 | `configure()` / `current_config()`；`submit.py` 拆成 `submit/` 包 |
| 3.1.0 | web 150×45 验证码自学习识别（`--captcha-learn`） |
| 3.2.0 | 批量编排 `run_batch()` / `gen4399 batch`；`captcha label/solve` |
| 3.3.0–3.31.2 | 验证码字库、账号运维等增强；历史版本细节请直接查 [CHANGELOG.md](../CHANGELOG.md) |
| 2026-12-31 | 移除其他形态的实现，仓库只保留纯 Python 实现（见 CHANGELOG） |
| 2026-12-31 | 全仓移除 dry-run / `--yes` 预演：API 调用与 CLI 命令即提交（历史变更，见 CHANGELOG） |

`docs/notes/review-1.8.1.md` 与 `docs/notes/suggestions-1.10.0.md` 是两轮
「审查 → 修复 → 验证」的历史记录；文件头标注了当时的闭环状态，路径/行号/数字
都只代表当时快照。当前代码已与那时不同（例如单文件 `remote.py` 已拆成
`gen4399/remote/` 包），请以当前源码为准。

---

## 10. 已知限制（源码核对）

以下均为当前实现可核对的行为，不是猜测；修改前请同时更新相关文档与测试。

| # | 限制 | 依据 |
|---|---|---|
| 1 | 子命令模式不支持 `-v/--verbose`：`-v` 写在子命令前会被当成 legacy 参数并解析失败，写在子命令后会报未知参数 | `cli.main()` 按 `argv[0]` 选 parser；子 parser 未定义 `-v` |
| 2 | CLI `generate` / `-u` 批量未启用 `unique`；`--account` 无跨账号去重 | `_cmd_generate()` 调用 `generate_many/generate_usernames` 未传 `unique`；`_cmd_account()` 循环生成 |
| 3 | `--account` 直接输出明文密码；`Account.to_dict()` 含明文 | `_cmd_account()`、`Account.to_dict()` |
| 4 | `generate --verify` 会联网，`generate` 子命令不接受 `--offline`；legacy `--offline` 也不会阻止 `-u --verify` | `_cmd_generate()` 未调用 `_offline()` |
| 5 | legacy `--check` / `--check-form` / `--form-fields` 的 `--output` 无效 | 对应 `_cmd_*` 未写文件 |
| 6 | `check_username()` 对非空、非 HTML、无非法关键词的响应一律判 `taken` | `_classify_availability()` |
| 7 | `fetch_suggested_usernames(with_availability=True)` 可返回 `available=False` 的项 | 该分支跳过 `verify_available` 重试，最后逐个查询但不重取 |
| 8 | `verify_rules.py` 遇到第一个网络错误即返回 2；非法 URL 的 `ValueError` 未捕获 | `scripts/verify_rules.py` |
| 9 | unified 验证码重提交只显式回填 `username`/`password`/`passwordveri`，实名字段取决于响应页 hidden | `_captcha_retry_payload()` |
| 10 | `batch --verify-login` 复核失败时，账号记录已按注册结果写入 `output`，不会撤销 | `run_batch()` 先 append 再 login 复核 |
| 11 | `--min-interval` 在部分命令中最后一项处理后也会 sleep | `_sleep_between()` 位于循环体内（`_cmd_account` / `_cmd_prepare` / `_cmd_submit` / `_cmd_generate` 等） |
| 12 | `--account -c 0`（或负数）不报错、输出为空、退出码 0 | `_cmd_account()` 直接 `range(count)` |
| 13 | 提交成功判定仍是启发式，依赖服务端表单/接口结构；4399 改版可能失效 | `_submit_classify.py`、`parse_registration_form()` |
| 14 | `prepare` 默认在线查重（`verify_username=True`）；完全离线时需 `verify_username=False` / `--offline`，且离线无法完成提交 | `registration.py`、`submit/web.py`、`submit/unified.py` |
| 15 | `RegistrationBundle.to_dict()` 默认 `include_secrets=True` | `registration.py` |
| 16 | 身份文件解析错误可能带原始行（含身份证号） | `parse_profile_line()` 的格式错误分支 |
| 17 | 用户名生成的重试循环几乎不会命中（候选本身必然合规）；`generate_many(unique=True)` 无可用空间预估 | `core.generate_username()` / `_generate_batch()` |
| 18 | `config.configure()` 修改进程级全局 `submit.UNIFIED_SEND_REALNAME`，不是线程隔离的；已导入到 `constants` 的值不会同步更新 | `config.py`、`constants.py` 的导入快照 |
| 19 | `--min-interval` 只在 `prepare` / `submit` / `account` 与生成用户名且带 `--verify` 的 `generate` 中 sleep；`batch` 用 `--interval/--jitter`，`accounts check` 用 `--delay`，`fetch`/`login`/`captcha fetch` 不使用 | `_sleep_between()` 的调用点 |

---

## 11. 上手路径与常用命令

```bash
pip install -e ".[dev]"          # 安装（运行时零依赖）
python -m pytest                 # 测试（需要 dev 依赖）
python -m pytest --doctest-modules gen4399 -q
python -m coverage run --branch -m pytest -q && python -m coverage report
ruff check .
mypy gen4399
python scripts/verify_rules.py   # 联网 GET 冒烟
```

```python
from gen4399 import *
generate()                                # 16 位合规密码
generate_many(5, unique=True)             # 5 个互不相同
validate("123456")                        # [Violation(code='all_digits', ...)]
generate_username(length=12)              # 小写+数字
check_username("abc12345")                # UsernameAvailability(available/kind/...)
prepare_registration(profile)             # 一键准备（默认在线查重）
prepare_registration(profile, path="unified")
prepare_registration(profile, path="web")
submit_registration(bundle)                # 调用即提交（仅本人身份）
```

```bash
python -m gen4399 generate -n 20 -c 5
python -m gen4399 check password "Abc12345"      # 退出码 0/1
python -m gen4399 account --offline -c 3
python -m gen4399 prepare --profile-file ids.txt --json --output out/
python -m gen4399 form build abc12345 Abc123456 --realname 张三 --idcard 460206194611192084
python -m gen4399 submit --realname 张三 --idcard 460206194611192084                    # 子命令默认 unified，调用即提交
python -m gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084    # web 路径，调用即提交
python -m gen4399 submit --realname 张三 --idcard 460206194611192084 --captcha-matcher
python -m gen4399 batch --profile-file identities.txt
python -m gen4399 login myaccount --password 'mypassword'
python -m gen4399 accounts stats --file accounts.json
python -m gen4399 rules
```

---

## 12. 总体评价

**优点**：

- 领域边界清晰、目标克制（库不自动提交、提交必须显式开启），规则来源与维护流程有记录；
- 分层干净、单向依赖、`__init__` 门面 + 46 个 `__all__` 名字、`py.typed`；
- 纯标准库实现 AES/DES 与远程/提交层，运行时零依赖；
- 远程层有重试策略对象、抖动、`Retry-After`、总预算、结构化错误、HTML 解析健壮性、
  结构化可用性结果，以及 CookieJar 会话 + 单次注册请求（web GET 用 `get_once()`、unified POST 单次）；
- 库不会自行提交（`prepare` 只准备；显式调用或运行 submit/batch/make_account 即
  提交）、注册请求不自动重试（web 注册 GET 用 `get_once()`、unified 注册 POST
  单次；限流明确未建号才整体重试）、结果对象脱敏、只发往 4399
  官方端点；
- 验证码支持两条路径，内置 60×30 模板识别器与 web 自学习字库，并提供人工/外部
  命令/自动回退；
- 工程配置完整：CI、coverage 阈值、ruff、mypy（观察项）、doctest、pre-commit、
  SECURITY/CONTRIBUTING/CHANGELOG。

**主要短板**：

- CLI 双模式是维护瓶颈（两套 parser、`set_defaults` 机制），存在子命令 `-v` 失效、
  多命令静默优先级等一致性问题；
- PII 打码口径不统一（`--account`/`make_account` 明文密码、`username` 明文、`to_dict`
  默认含密），与「默认打码」的总体口号有差距；
- 远程分类是启发式（`check_username` 的未知响应兜底、`with_availability` 可返回
  unavailable 项）；
- 提交成功判定依赖 4399 表单/接口结构；unified 验证码重试的实名字段取决于响应页
  hidden，存在实现边界；
- 规则与提交协议都依赖 4399 前端，天然会过期；`verify_rules.py` 只是关键词冒烟。

**一句话**：这是一个「小而完整」的领域工具库——核心规则/表单/远程/编排设计扎实，
提交与验证码能力覆盖 web/unified 两条路径，并把边界（不自动提交、注册请求不重试、
成功判定启发式、PII 处理差异、CLI 限制）写在文档里；后续最值得做的是收敛 CLI 双模式
与统一 PII 打码，并持续核对提交协议（字段、端点与加密开关）。

---

*本文基于 2026-12-31 工作区快照，规则版本 `4399-2026-11`。若源码更新，请以源码为准
并同步更新本文。*
