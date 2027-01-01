# gen4399

> 这个项目原本是为男朋友写的，不过现在嗯...算了

生成与校验**符合 4399 注册规则**的密码与账号名，并可选地准备、提交注册数据。
纯 Python 实现、零运行时依赖（只用标准库）。包版本见 `gen4399.__version__`
（本快照为 `3.31.2`）。

- 本地：生成 / 校验密码、用户名，估算熵，批量生成（可保证不重复）
- 远程：封装 4399 官方 `regFrame.do` / `isExist.do` 两个公开接口
  - `fetch_suggested_username()` —— 取服务端「为您分配的账号」
  - `check_username()` / `is_username_available()` —— 查询用户名是否可注册
- 表单：`web` / `unified` 两条注册路径的字段定义 + 提交前本地整表校验（不联网）
- 编排：`prepare_registration()` 一键准备好「可照着填 / 可直接提交」的注册数据
- 提交：`submit_registration()` / `gen4399 submit` / `gen4399 batch` 调用即提交到 4399；
  `prepare` 只准备、不提交，库不会自行发起注册；支持 `web` 与 `unified` 两条路径
- 验证码：两条路径都按协议处理图形验证码；库里自带 60×30 模板识别器、web
  150×45 自学习字库，以及人工输入 / 外部命令 / 自动回退等回调组合
- 身份信息：可从 `姓名|身份证号[|QQ]` 格式的 txt 批量读取
- 登录：`login()` 用账号密码换登录 Cookie，用于复核「这个号能不能登」
- 批量：`run_batch()` / `gen4399 batch` 多身份编排、节奏、失败熔断与汇总
- 账号运维：`gen4399 accounts` 查看 / 统计 / 导出 / 去重 / 登录复核本地账号文件
- 传输层：代理 / 代理池 / 随机 User-Agent，统一由 `TransportOptions` 传参
- 运行期配置：`configure(unified_send_realname=...)`、`current_config()`

> **提交是显式动作**：`prepare_registration()` 只准备数据，不会提交；库不会自行
> 发起注册。显式调用 `submit_registration()`，或运行 `gen4399 submit` /
> `gen4399 batch` / `scripts/make_account.py`，都会直接发送注册请求；
> 调用前请先确认身份与协议。
>
> 请只使用你本人的真实身份信息，并遵守 4399 的用户协议。项目早期记录中，
> 已用于实名绑定的身份证再次注册曾被服务端以 `姓名身份证不匹配` 拒绝；
> 该文案与「实名信息本身不通过」相同，本库无法仅凭响应区分。请只使用本人、
> 未绑定过 4399 的身份证。

## API 分层

日常只需要顶层这几个名字：

```python
from gen4399 import RegistrationProfile, prepare_registration, submit_registration
```

顶层 `__all__` 共 **46 个**名字：

| 类别 | 名字 |
|---|---|
| 生成 / 校验（9） | `generate` `generate_many` `generate_username` `generate_usernames` `validate` `is_valid` `validate_username` `is_valid_username` `entropy_bits` |
| 身份（4） | `RegistrationProfile` `InvalidProfileError` `load_profiles` `parse_profile_line` |
| 编排（3） | `prepare_registration` `RegistrationBundle` `RegistrationError` |
| 提交 / 登录 / 批量 / 配置 / 验证码（12） | `submit_registration` `SubmitResult` `SubmitError` `login` `LoginResult` `run_batch` `BatchSummary` `BatchItem` `configure` `current_config` `CaptchaSolver` `CaptchaSolverError` |
| 远程（8） | `RemoteError` `check_username` `is_username_available` `fetch_suggested_username` `fetch_suggested_usernames` `generate_available_username` `generate_account` `Account` |
| 传输（4） | `TransportOptions` `ProxyPool` `ProxyError` `random_user_agent` |
| 版本（1） | `__version__` |
| 规则元信息 / 表单表（5） | `RULES_VERSION` `RULES_CHECKED_AT` `RULES_SOURCES` `ProfileLoadErrors` `FORMS` |

其余名字（常量、表单细节、错误子类、更多验证码函数等）**仍然可以
`from gen4399 import X`**（如 `prompt_captcha_solver`、`make_solver`），
只是不再属于公共契约、也不进 `from gen4399 import *`。按域取更清晰：

| 模块 | 内容 |
|---|---|
| `gen4399.core` | 生成 / 校验 / 熵 / 违规对象 / 长度常量 / 异常族 |
| `gen4399.identity` | `RegistrationProfile`、姓名 / 身份证 / QQ 校验、txt 批量读取 |
| `gen4399.forms` | 表单字段定义、整表校验、`build_registration_fields()` |
| `gen4399.registration` | `prepare_registration()`、`RegistrationBundle` |
| `gen4399.remote` | 服务端分配账号 / 查重接口、`RetryPolicy`、远程错误类型 |
| `gen4399.submit` | `submit_registration()`、`SubmitResult`、提交端点与字段策略常量 |
| `gen4399.captcha` | 人工 / 外部命令 / 模板 / 自学习等验证码回调与 `make_solver()` |
| `gen4399.constants` | 规则版本、长度限制、端点 URL、`UNIFIED_DROP_FIELDS` 等纯常量 |
| `gen4399.transport` | `TransportOptions`（超时 / 代理 / 代理池 / 随机 UA / 重试） |
| `gen4399.proxy` | `ProxyPool`、`ProxyError`、`normalize_proxy()` |
| `gen4399.ua` | `random_user_agent()` |
| `gen4399.login` | `login()`、`LoginResult`（账号密码换登录 Cookie） |
| `gen4399.batch` | `run_batch()`、`BatchSummary`、`BatchItem`（批量编排） |
| `gen4399.account` | 账号记录落盘、读取、去重、导出、统计、登录复核 |
| `gen4399.config` | `configure()`、`current_config()`（运行期开关） |
| `gen4399.cli` | `build_parser()` / `build_subcommand_parser()` / `main()` |

> `gen4399.constants` 是常量的**完整**出口：`ENCRYPTED_FIELDS`、`VERIFY_URL`、
> `UNIFIED_CAPTCHA_API` 这类实现细节只在这里（以及 `gen4399.submit`）导出，
> 不占顶层命名空间。

## 目录结构

```
gen4399/               运行时包（纯标准库）
  core.py / identity.py / forms.py / registration.py
  remote/              传输层 _http.py + 业务层 _api.py
  submit/              web.py / unified.py / _common.py / __init__.py
  captcha.py / captcha_web.py / _captcha*.py
  _aes.py / _des.py / _rules.py / _width.py
  login.py / batch.py / account.py / transport.py / proxy.py / ua.py
  config.py / constants.py / cli.py / __main__.py
  _web_captcha_seed.json / py.typed
tests/                 测试用例（unittest 为主，test_properties.py 依赖 pytest/hypothesis）
scripts/               make_account.py（跑一次拿一个号）、verify_rules.py（规则冒烟）
docs/                  rules / submit / faq / project-overview / notes（早期历史自审记录）
.github/workflows/     ci.yml（3.14 矩阵）、python.yml（3.14 测试 + 离线自检）
pyproject.toml         版本单一来源、依赖与工具配置
README.md / CHANGELOG.md / SECURITY.md / CONTRIBUTING.md / LICENSE
```

完整的逐文件说明与数据流见 [docs/project-overview.md](docs/project-overview.md#3-仓库地图)。

## 安装

```bash
pip install -e .            # 运行时零依赖
pip install -e ".[dev]"     # 开发：pytest / coverage / ruff / mypy / hypothesis 等
```

也可以不安装，直接在仓库根目录 `import gen4399`。

- 要求 **Python >= 3.14**（`pyproject.toml` 的 `requires-python`）。
- 运行时只用标准库；`pip install -e .` 不会拉入第三方运行时依赖。
- 内置验证码识别器、web 自学习字库解码、人工放大识别需要本机 **ImageMagick**
  （`magick` / `convert`）；`auto` 识别器的 OCR 回退需要本机 **tesseract**。
  这两项都是可选依赖，没装时可以在遇到验证码时改用人工输入 / 外部命令。

## 快速开始

```python
from gen4399 import (
    generate, generate_many, validate, is_valid,
    generate_username, generate_usernames,
    validate_username, is_valid_username,
)

generate()                      # 16 位随机密码
generate(length=20)             # 20 位
generate(prefix="lg")           # 以 "lg" 开头的 16 位（总长度仍为 16）
generate(suffix="gz")           # 以 "gz" 结尾的 16 位
generate(prefix="lg", suffix="gz", length=20)
generate_many(5)                # 一次生成 5 个
generate_many(5, unique=True)   # 保证 5 个互不相同

is_valid("Abc12345")            # True
validate("123456")              # [Violation(code='all_digits', ...)]

# 账号名（用户名）
generate_username()             # 12 位小写字母 + 数字
generate_username(length=16)
generate_username(prefix="u", suffix="gz")
generate_usernames(5, unique=True)

validate_username("abc12345")   # []
validate_username("4257220954") # []（纯数字允许，4399 自动账号就是纯数字）
validate_username("abc_12345")  # [Violation(code='charset', ...)]
```

> 密码规则：长度 6~20、只允许 ASCII 字母和数字、不能纯数字 / 纯小写 / 纯大写。
> 用户名规则：长度 6~20、只允许 ASCII 字母和数字、允许纯数字。
> 生成默认用 `CHARSET`（大小写字母 + 数字，62 个）生成密码，
> 用 `USERNAME_CHARSET`（小写字母 + 数字，36 个）生成用户名。
>
> `generate_many()` / `generate_usernames()` 的 `unique` 默认是 `False`。
> **CLI 的 `generate` / `-u` 批量没有启用 `unique`**，`--account` 也没有跨账号去重；
> 需要保证互不重复请用 Python API 的 `unique=True` 或自行去重。

熵估算：

```python
from gen4399 import entropy_bits

entropy_bits()                       # 16 位密码的随机部分熵
entropy_bits(20, 2, 2)               # 总长 20、前缀 2 位、后缀 2 位
entropy_bits(12, charset_size=36)    # 按用户名 36 字符集估算
```

`entropy_bits()` 计算 `(length - prefix_length - suffix_length) * log2(charset_size)`，
不校验 6~20 的长度范围（CLI 的 `--entropy` 会额外校验）。

## 远程接口（调用 4399 官方 API）

```python
from gen4399 import (
    fetch_suggested_username, fetch_suggested_usernames,
    check_username, is_username_available, RemoteError,
)

# 1) 取服务端分配的账号（形如 4257237567）
name = fetch_suggested_username()

# 拿到后自动查重（被占用会继续尝试）
name = fetch_suggested_username(verify_available=True)

# 支持追加前后缀（服务端账号 + 自定义前缀/后缀）
name = fetch_suggested_username(prefix="u", suffix="gz")   # 'u4257237567gz'

# 接口有频率限制，拿不到时可降级到本地生成
name = fetch_suggested_username(fallback_to_local=True)

# 批量：unique 默认 True，凑不满数量会抛 RemoteError
names = fetch_suggested_usernames(3, unique=True)

# 2) 查询用户名是否还能注册（官方 isExist.do）
res = check_username("abc12345")
res.available     # True / False
res.kind          # 'available' / 'taken' / 'invalid'
res.message       # '0' 或服务端说明等

is_username_available("abc12345")   # True / False
```

- `fetch_suggested_username()` 默认 `retries=4`、`retry_delay=5.0`：外层取号最多 4 次，
  退避从 5 秒起指数递增（单次封顶 60 秒，自动加 ±25% 抖动）。
  `max_total_seconds` 可给整个调用设总时间预算。
- `fetch_suggested_usernames(count, unique=True)` 在 `unique=True` 时最多尝试
  `count * 3` 次；尝试用尽仍凑不满抛 `RemoteError`，不会静默少返回。
  `with_availability=True` 返回 `UsernameAvailability` 列表，会逐个再查一次
  `isExist.do`；列表里可能包含 `available=False` 的项，调用方需自行判断。
- `check_username()` 把 `isExist.do` 的响应分类为 `available`（响应体 `"0"`）、
  `taken`（非 0 的业务文案）、`invalid`（名称本身不合法的提示）；空响应或 HTML
  错误页会抛 `RemoteParseError`，不会静默当成「已被注册」。
  `validate_input=True` 时先用本地规则拦截明显非法的名字，不发网络请求。
- 远程 GET 请求按 `RetryPolicy` 重试：`RetryPolicy` 自身的默认值是
  `attempts=3`、`base_delay=0.5`、`max_delay=10`；取号 / 查重实际使用的默认策略
  (`DEFAULT_FETCH_RETRY_POLICY` / `DEFAULT_CHECK_RETRY_POLICY`) 是 `attempts=2`、
  `max_delay=2`。超时、网络错误、5xx、429 会重试，其它 4xx 直接抛出；优先采用
  服务端 `Retry-After`。可用 `timeout=`、`retry_policy=` 控制。
- **注册请求不自动重试**：web 的注册 GET 由 `RemoteSession.get_once()` 发送、
  unified 的注册 POST 也只尝试一次（防止超时后重复提交）；唯一例外是服务端明确返回
  `throttled` 时由 `submit_registration()` 做整体退避重试，见下文。普通只读 GET
  （注册页、用户名校验、encryptCode、验证码图等）仍按 GET 重试策略执行。

## 代理与随机 UA

4399 对单 IP 的注册频率有限制；需要换 IP / 换指纹时用传输层选项：

```python
from gen4399 import (
    ProxyPool, TransportOptions, prepare_registration, submit_registration,
)

pool = ProxyPool.from_file("proxies.txt", strategy="round-robin")  # 一行一个
opts = TransportOptions(proxy_pool=pool, random_user_agent=True, timeout=15)
# profile 为前面创建的 RegistrationProfile 实例

bundle = prepare_registration(profile, path="unified", transport=opts)
result = submit_registration(bundle, transport=opts, captcha=matcher_captcha_solver())
```

```bash
# CLI / make_account.py 同款参数
gen4399 submit --form-path unified --proxy http://127.0.0.1:8080 --random-ua
gen4399 submit --form-path unified --proxy-file proxies.txt --proxy-strategy random --random-ua
python scripts/make_account.py --form-path unified --proxy-file proxies.txt --random-ua
```

| 选项 | 说明 |
|---|---|
| `--proxy URL` | 单个 HTTP(S) 代理；`host:port` 会自动补 `http://` |
| `--proxy-file FILE` | 代理池，一行一个，`#` 注释 |
| `--proxy-strategy` | `round-robin`（默认）/ `random` |
| `--random-ua` | 每个会话随机生成浏览器格式的 User-Agent |
| `--proxy-sticky` | 粘住代理池里的第一个代理（查重 + 提交同一个 IP） |
| `--proxy-check` | 建会话前先探活代理，坏的自动换下一个 |

- `ProxyPool.from_file()` / `from_lines()` 只接受 HTTP(S) 代理（`normalize_proxy()`
  会补 `http://`、校验 host:port）；SOCKS 需要额外依赖，本库保持零运行时依赖。
- `TransportOptions` 的 `proxy` 与 `proxy_pool` **只能二选一**；同时给会抛
  `ValueError`。`sticky=True` 时第一次选中的代理会被缓存，直到
  `reset_sticky()`；`verify_proxy=True` 会先 GET `verify_url`（默认
  `https://www.4399.com/`）探活，池里全不可用抛 `ProxyError`。
- 每次 `new_session()` 按策略取代理；同一会话内（GET → 注册 GET / POST → 验证码）复用
  同一个代理与 CookieJar。
- `TransportOptions.random_user_agent=True` 时，每个会话会生成一条随机但格式
  合法的浏览器 UA（Chrome / Edge / Firefox / Safari × Windows / macOS / Linux）。
- **注意**：经代理发送的请求会暴露给代理运营者；结合 4399 的 AES/DES 口令与算法
  都公开，代理方等同于能看到明文姓名/身份证/密码。只在完全信任的代理上使用。

## 自动探测可用性 / 生成账号

```python
from gen4399 import (
    generate_available_username,   # 本地生成 + 服务端确认可注册
    generate_account,              # 一键生成 Account(username, password)
)

name = generate_available_username()      # 保证 isExist.do 返回可用
acc = generate_account()                  # 默认已查重账号名
print(acc.username, acc.password)
repr(acc)                                 # 密码打码，可安全写日志
```

> `generate_account(username="ab", verify_username=False)` 这种显式指定非法
> 用户名的用法会直接抛 `ValueError`——即使跳过在线查重也会做本地校验。
>
> 账号名可以「预探测」（官方 `isExist.do`）；**密码无法预探测**——
> 4399 没有密码校验接口，只有注册提交时才校验。密码侧由本库 `validate()`
> 在本地保证通过公开规则。

`Account` 的 `repr()` 密码打码、`masked()` 返回打码副本；但 `to_dict()` 与
`save()` 默认包含**明文密码**（`save()` 文件权限 0600）。

## 注册表单（字段定义 + 本地校验）

`get_form()` 返回某个注册路径的表单定义。**注意区分**：表单定义的字段数（`web` 8 个、
`unified` 15 个）与真正提交时的字段并不相同；真正提交的字段见
[提交注册](#提交注册web--unified)一节。

```python
from gen4399 import get_form, check_registration_form

form = get_form("web")            # 或 "unified"
for f in form.fields:
    print(f.name, f.label, "必填" if f.required else "选填", f.note)

res = check_registration_form(
    "abc12345", "Abc123456",
    path="web",
    realname="张三",
    idcard="460206194611192084",
    qq="123456789",
)
res.ok          # True
res.errors      # {}
res.messages()  # []
```

- `check_registration_form()` 是**纯本地**校验：用户名、密码、确认密码、姓名、
  身份证、QQ。它不检查协议勾选、隐藏域等页面控件，也不联网、不提交。
- `build_registration_fields()` 只按表单字段顺序组装 `{参数名: 值}`，**不校验**；
  生成清单后再用 `check_registration_form()` 校验。

| 路径 | 注册页 | 表单提交地址（`submit_url`） |
|---|---|---|
| `web` | https://web.4399.com/user/reg.php | `GET /user/?_c=reg` |
| `unified` | https://u.4399.com/register.html | `POST /ptlogin/register.do` |

> `web` 真正提交前会先 GET `https://web.4399.com/user/reg.php`，再 GET
> `/user/?_c=reg&_a=checkUser&type=user` 做用户名校验；`state=true` 才继续，
> 否则返回 `kind="rejected"`。校验通过后取 `encryptCode`、DES 加密，最后 GET
> `/user/?_c=reg&jsoncallback=<cb>&…` 提交；详见 [docs/submit.md](docs/submit.md)。
> `unified` 仍是 `POST /ptlogin/register.do`。

单独校验字段也可用 `validate_realname()` / `validate_idcard()` / `validate_qq()`。

### 身份信息（姓名 + 身份证）

```python
from gen4399 import (
    RegistrationProfile, InvalidProfileError,
    check_registration_form, build_registration_fields,
)

profile = RegistrationProfile(
    realname="张三",
    idcard="460206194611192084",
    qq="123456789",
)

profile.is_valid()          # True
profile.errors()            # {} 或 {'idcard': ['身份证号校验码不正确，请核对']}
profile.masked_idcard()     # '460206********2084'，可安全写日志
profile.masked()            # '张* 460206********2084 qq=12*******'
profile.require_valid()     # 不合规时抛 InvalidProfileError

# 校验整套表单
check_registration_form("abc12345", "Abc123456", profile=profile).ok

# 生成「照着填」的清单（只组装数据，不提交）
build_registration_fields("abc12345", "Abc123456", profile=profile)
# {'cid': '3000', 'login_name': 'abc12345', 'login_password': 'Abc123456',
#  'relogin_pwd': 'Abc123456', 'qq': '123456789', 'true_name': '张三',
#  'sfz': '460206194611192084', 'agree': 'on'}
```

校验规则（均复刻 4399 前端逻辑）：

- 姓名：2~30 位中文（含 `·` / `•`），或英文姓名（空格分隔）。
- 身份证：18 位；出生日期合法（1850~2050）；GB 11643 校验码正确。
  15 位身份证不被 4399 接受（`validate_idcard()` 也会报错）。
- QQ：选填；空串合法；填写时需为 4~11 位数字；会先 `strip()`。

> 身份信息默认只在本机内存中使用。只有显式调用 `submit_registration()`，或运行
> `gen4399 submit` / `gen4399 batch` / `scripts/make_account.py` 时，姓名、身份证等
> 字段才会发往 4399 官方端点；`prepare_registration()` 只准备、不提交。
>
> **打码范围**：`RegistrationBundle.masked_fields()`、`as_text()` 与
> `build-form` 的默认输出会遮身份证、密码、姓名、QQ/email；
> `RegistrationBundle.to_dict(include_secrets=False)` 的顶层 `realname` 与 `qq`
> 也打码，`username` 仍是明文。写日志前请按需要再处理；详见 [SECURITY.md](SECURITY.md)。

### 一键准备注册数据

```python
from gen4399 import RegistrationProfile, prepare_registration

profile = RegistrationProfile("张三", "460206194611192084", qq="123456789")
bundle = prepare_registration(profile)        # 生成用户名 → 查重 → 生成密码 → 校验 → 组装字段

print(bundle.username)        # 已查重可用
print(bundle.password)        # 合规密码
print(bundle.fields)          # 只读映射，按表单字段顺序
print(bundle.as_text())       # 可读清单（身份证/密码/姓名/QQ 打码）
print(bundle.masked_fields()) # 打码后的字段字典（同上）

# 自定义用户名前后缀（计入总长度，至少留 1 位随机）
bundle = prepare_registration(profile, prefix="u", suffix="gz")

# 拿不到网络时也可离线准备
bundle = prepare_registration(profile, verify_username=False)
```

`prepare_registration()` 的签名：

```python
prepare_registration(
    profile, *, path="web", username=None,
    username_length=12, password_length=16,
    prefix="", suffix="",
    verify_username=True, app_id="u4399", timeout=10.0,
    retry_delay=0.0, retry_policy=None, transport=None,
) -> RegistrationBundle
```

- `path` 默认 `web`；可选 `unified`。
- `verify_username=True`（默认）会调用官方 `isExist.do` 查重；离线时传 `False`。
- `username` 与 `prefix` / `suffix` 互斥；显式 `username` 且 `verify_username=True`
  时不可用会抛 `RegistrationError`。
- 密码永远本地生成（4399 没有密码预校验接口）。
- `bundle.fields` 是**表单字段**映射（`build_registration_fields()` 的结果），
  不是最终注册请求的 payload；`SubmitResult.field_names` 才是提交时的字段名。
- `RegistrationBundle.save(path, show_pii=False)` 默认打码并写 0600；
  `to_dict(include_secrets=True)` 的默认值是**含明文**，需要脱敏请传 `False`。

错误层级：`RegistrationError` / `InvalidProfileError` / `RemoteError` 都继承
`Gen4399Error`；远程错误子类有 `RemoteTimeoutError`、`RemoteHTTPError`、
`RemoteParseError`。

> 长度参数是**总长度**，前缀和后缀都算在内；两者相加必须至少留 1 位随机部分。

### 从 txt 批量读取身份信息

`ids.txt` 每行一个身份：`真实姓名|身份证号`，可选第三列 QQ；
空行与 `#` 开头的注释会跳过，支持全角竖线 `｜`、UTF-8 BOM，首行像表头时自动跳过：

```text
# 我的身份
张三|460206194611192084
李四|440106198101010155|123456789
```

```python
from gen4399 import load_profiles, parse_profile_line

profiles = load_profiles("ids.txt")      # list[RegistrationProfile]，已逐行校验
profiles[0].masked()                     # 可安全打印

parse_profile_line("张三|460206194611192084|123456789")   # 单行解析

for profile in profiles:
    bundle = prepare_registration(profile, verify_username=False)
    print(bundle.as_text())
```

- `load_profiles()` 默认 `encoding="utf-8-sig"`、`errors="raise"`（任一行不合法即报错，
  错误带行号）、`dedupe=True`（按身份证号去重）、自动识别表头。
  `errors="skip"` 可跳过坏行；`path="-"` 从 stdin 读取。
- CLI / `scripts/make_account.py` 未显式指定编码时先按 UTF-8-SIG，解码失败回退
  **GB18030**；也可用 `--profile-encoding` 显式指定。
- 身份文件权限过宽（POSIX 下 group/other 有权限）会发 `UserWarning`，建议
  `chmod 600`。`sfz.txt` / `accounts.json` 已在 `.gitignore` 中。

CLI 默认身份文件：如果既没给 `--profile-file`，也没给 `--realname/--idcard/--qq`，
CLI 会读取**当前目录下的 `sfz.txt`**（`profile check` 同理）；`--profile-file -`
表示 stdin。`--profile-file` 与 `--realname/--idcard`、`--qq` 互斥。

## 图形验证码

`submit_registration` / `submit` / `batch` / `make_account.py` 都接受验证码回调：
`CaptchaSolver = Callable[[bytes], str]`，入参是验证码图片的原始字节，返回识别文本。
**两条注册路径都处理验证码**：

- `web`：首次注册 GET 返回 `code=200` 时，取 150×45 图片 → 调回调 → `verifyCode`
  → 重新取 `encryptCode`、重新 `encode_4399` 加密 → 带 `chk_code` 的 GET 重提交
  （见 [docs/submit.md](docs/submit.md)）。
- `unified`：响应重渲染成带 `inputCaptcha` / `captcha.do?captchaId=…` 的表单时，
  取图 → 调回调 → 带 `inputCaptcha`（或回退 `fCaptcha`）重提交。
  `sessionId` 会换成本次页面的 captchaId。

库里**自带多种现成实现**，它不是「只提供接口、不做识别」：

| 函数 | 用途 | 依赖 |
|---|---|---|
| `matcher_captcha_solver()` | 内置模板识别器，专解 unified 的 60×30 四位验证码（25 个手扣字形模板） | 本机 ImageMagick 解码 |
| `learning_captcha_solver(bank_path=None, prompt=None)` | web 150×45 自学习字库：骨架化 + 24×32 归一化 + chamfer 最近邻（含 ±1 平移） | 本机 ImageMagick 解码 |
| `prompt_captcha_solver(directory=None, zoom=1)` | 存图（0600）+ 人工输入；`zoom>1` 时用 ImageMagick 放大 | 无（放大需 ImageMagick） |
| `command_captcha_solver(command, timeout=30.0)` | 外部命令：PNG 从 stdin 传入，stdout 第一行作为结果 | 外部命令 |
| `auto_captcha_solver(prompt_fallback=True, timeout=30.0)` | 内置识别器 → 本机 OCR（`tesseract`）→ 人工输入 | 见左 |
| `save_captcha_images(solver, directory)` | 给任意 solver 套一层「识别前先把图落盘」 | 无 |
| `make_solver(...)` | 按 CLI 参数组合：`learn` > `command` > `matcher` > `auto` > `prompt` | 见左 |

- `default_bank_path()` 是 `~/.gen4399/web_captcha_bank.json`；随库附带的种子字库是
  `gen4399/_web_captcha_seed.json`，实际包含 **29 个字符、414 个字形样本**。
  `WebCaptchaBank()` 在用户字库不存在时会**把种子读进内存**作为初始样本，但
  `path` 仍指向用户字库路径；`save()` / `feedback()` / `captcha label` 写的是用户
  字库，不会改写包内种子。自定义 `bank_path` 不存在时不会自动加载种子。
- 在 web 路径，服务端 `verifyCode` 判定通过后，`submit_registration` 会调用
  solver 的 `feedback(image, code, accepted)`（如果存在），把 4 个字形连同答案
  写进字库；每个字符最多保留 12 个样本。识别把握不足时，
  `learning_captcha_solver` 可以调用传入的 `prompt` 回调问人。
  （unified 路径没有 `verifyCode` 这一步，不会调用 `feedback`。）
- `matcher_captcha_solver()` 只接受 60×30；尺寸不符或没有 ImageMagick 会抛
  `CaptchaSolverError`，可据此回退到其他方式。
- `auto_captcha_solver()` 的实际顺序是「内置模板识别器 → OCR → 人工」，与
  `--captcha-auto` 的帮助文案略有差异，以实现为准。
- 用量大的 web 路径建议 `--captcha-learn`（自学习字库）；unified 的 60×30 用
  `--captcha-matcher`。web 验证码和 unified 验证码字形不通用，不能直接把
  web 的图套 unified 模板。
- `CaptchaSolverError` 继承 `Gen4399Error`；回调/外部命令失败会被 CLI 统一处理。
- 没有传 `captcha` 时，遇到验证码会返回 `kind="captcha"`，不会重试。

CLI 相关参数（`submit` / legacy `--submit` / `batch` / `make_account.py`）：

| 参数 | 说明 |
|---|---|
| `--captcha-prompt` | 每轮保存图片并人工输入 |
| `--captcha-cmd CMD` | 外部命令识别（PNG stdin → stdout 第一行；命令经 shell 执行，不要拼接不可信输入） |
| `--captcha-matcher` | 内置 60×30 模板识别器 |
| `--captcha-auto` | 内置识别器 → OCR → 人工回退 |
| `--captcha-learn [BANK]` | web 自学习字库；不给 BANK 用 `~/.gen4399/web_captcha_bank.json` |
| `--captcha-dir DIR` | 把每轮图片保存到目录（0600）；单独给**不识别** |
| `--captcha-zoom N` | 人工识别/落盘时用 ImageMagick 放大 N 倍 |
| `--captcha-attempts N` | 最多验证码轮数，默认 3（两条路径都用；必须 >= 1） |

web 验证码的标注/评估工具：

```bash
gen4399 captcha fetch --count 20 --dir captcha-samples   # 抓一批 web 验证码供标注
gen4399 captcha label captcha-samples                    # 人工标注，写入字库
gen4399 captcha solve captcha-samples/cap_000.png        # 用字库识别一张
gen4399 captcha bench captcha-samples                    # 留一法评估（需 labels.json）
```

## 提交注册（web / unified）

2.1.0 起支持 `unified`（ptlogin）路径提交，2.2.0 起也支持 `web` 路径，
2.3.0 起 web 路径支持图形验证码；当前两条路径的图形验证码、结果判定和
注册后复核都已接入。两者都是显式操作：`prepare_registration()` 只准备；显式调用
`submit_registration()`，或运行 `gen4399 submit` / `gen4399 batch` /
`scripts/make_account.py`，都会直接发送注册请求。库不会自行提交。

| 路径 | 提交流程 | 敏感字段处理 |
|---|---|---|
| `web` | `GET user/reg.php` → `GET user/?_c=reg&_a=checkUser&type=user` 校验用户名 → `GET user/?_c=login&_a=checkUser` 取 `encryptCode` → DES 加密 → `GET user/?_c=reg&jsoncallback=<cb>&…`（JSONP；字段在 query）；若返回 `code=200`：取图 → 识别 → `verifyCode` → **重新取 `encryptCode`、重新加密** → 带 `chk_code` GET 重提交 | 密码用页面同款 `encode_4399()`（DES/3DES）；`true_name`/`sfz` 明文在 GET query（URL） |
| `unified` | `GET regFrame.do` 取隐藏域/会话 → 按 `UNIFIED_DROP_FIELDS` 剔除 13 个隐藏域 → `POST register.do` | `sec=1` 时 AES-256-CBC 加密 `password`/`passwordveri`，且默认同时加密 `realname`/`idcard` |

> 协议细节（端点、字段表、AES/DES 参数、图形验证码、结果判定、历史抓包）见
> [docs/submit.md](docs/submit.md)；规则来源见 [docs/rules.md](docs/rules.md)。
> 历史记录（2026-11-08）中两条路径都曾真实建号成功；这些结果只代表当时版本与服务端状态，
> 不是当前版本的保证。请以 `SubmitResult.kind == "success"` 与登录
> https://u.4399.com/ 复核为准。
>
> **已用于实名绑定的身份证再次注册**曾在历史记录中被服务端拒绝（`msg="姓名身份证不匹配"`，
> `kind="rejected"`）；该文案无法区分「已绑定」与「实名不通过」。请只使用本人、
> 未绑定过 4399 的身份证。

### 验证码与字段策略

- **web**：提交前先 GET `/user/reg.php`，再 GET
  `/user/?_c=reg&_a=checkUser&type=user` 校验用户名（`state=false` 时返回
  `kind="rejected"`，`endpoint` 是校验接口）；然后 GET
  `/user/?_c=login&_a=checkUser` 取 `encryptCode`，DES 加密后 GET
  `/user/?_c=reg&jsoncallback=<cb>&…`（字段在 query）。首次返回 `code=200` 时：
  「取图 → 识别 → `verifyCode` → **重新取 `encryptCode`、重新加密** → 带
  `chk_code` 的 GET 重提交」；`captcha=` 不传则返回 `kind="captcha"`，不重试。
  `code=360` 是手机验证码，归为 `captcha`，本库不处理。
- **unified**：`regFrame.do` 的隐藏域原样回传曾让服务端返回空白「4399提示」页；
  库按 `UNIFIED_DROP_FIELDS`（13 个）剔除后提交。`UNIFIED_SEND_REALNAME` 默认
  **True**：`realname`/`idcard` 与密码一起 AES 加密后提交；设为 `False` 时
  只提交用户名/密码（注意仍要保留 13 个字段的剔除逻辑）。
- **unified 验证码**：响应重渲染成带 `inputCaptcha` / `captcha.do?captchaId=…`
  的表单时，`captcha=` 回调会被调用并带 `inputCaptcha` 重提交（字段名优先
  `inputCaptcha`，没有才回退 `fCaptcha`；`sessionId` 换成页面给的 captchaId）。
- `UNIFIED_DROP_FIELDS` 的 13 个字段：
  `crossDomainUrl`、`mainDivId`、`showRegInfo`、`includeFcmInfo`、
  `expandFcmInput`、`fcmFakeValidate`、`realnameValidate`、`userNameLabel`、
  `iframeId`、`email`、`reg_eula_agree`、`autoLogin`、`fCaptcha`。
- 端点、字段表、AES/DES 参数、历史样本见 [docs/submit.md](docs/submit.md)。

### API

```python
from gen4399 import (
    RegistrationProfile, prepare_registration,
    submit_registration, SubmitResult, SubmitError,
    prompt_captcha_solver,          # 人工识别（保存图片 + 终端提示输入）
    command_captcha_solver,         # 外部 OCR 命令（PNG stdin → stdout）
)

profile = RegistrationProfile("张三", "460206194611192084", qq="123456789")

# 两条路径都支持：web 与 unified
bundle = prepare_registration(profile, path="web")        # 或 path="unified"

# 显式提交（仅限本人真实身份，请先确认遵守 4399 用户协议）
result = submit_registration(
    bundle,
    captcha=prompt_captcha_solver(),      # 不传则遇到图形验证码返回 kind="captcha"
    captcha_attempts=3,                   # 最多 3 轮（默认），必须 >= 1
)
result.kind              # 'success' / 'rejected' / 'captcha' / 'throttled' / 'unknown'
result.endpoint          # 实际请求地址（web 为注册 GET，unified 为 POST）
result.encrypted_fields  # web: 2 个(DES)；unified: 4 个(AES，默认含实名)

if result:               # SubmitResult.__bool__ 等价于 result.ok
    print("判定成功：", result.message, "验证码轮次：", result.captcha_attempts)
else:
    print("未成功：", result.kind, result.message)
```

函数签名：

```python
submit_registration(
    bundle: RegistrationBundle, *,
    app_id: str = "u4399",          # 仅 unified 使用
    level: int = 4,                 # 仅 unified 使用
    timeout: float = 10.0,
    retry_policy: RetryPolicy | None = None,
    on_response: ResponseHook | None = None,   # 诊断用：收到注册请求的 HttpResponse
    captcha: CaptchaSolver | None = None,       # 图片字节 -> 验证码文本
    captcha_attempts: int = 3,                  # 最多重试轮数（>= 1）
    verify: bool = True,                        # 成功后是否用同会话复核账号
    transport: TransportOptions | None = None,
    throttle_retries: int = 1,                  # throttled 时整体重试次数
    throttle_backoff: float = 20.0,             # 首次退避秒数，之后翻倍
) -> SubmitResult
```

`on_response` 会在每次注册请求后收到原始 `HttpResponse`，不改变提交/判定行为；
回调抛出的异常会向上传播（此时注册请求已发出）。

`SubmitResult`（frozen dataclass；`repr()` 与 `to_dict()` 均已脱敏，可安全写日志）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `ok` | `bool` | 是否（可判定为）注册成功；`bool(result)` 等价于它 |
| `kind` | `str` | `success` / `rejected` / `captcha` / `throttled` / `unknown` |
| `message` | `str` | 人读说明；`rejected` 时是服务端错误文案（已脱敏） |
| `username` | `str` | 提交的用户名 |
| `path` | `str` | 注册路径：`web` 或 `unified` |
| `app_id` | `str` | 提交用的 appId；web 路径不适用，返回空串 |
| `endpoint` | `str` | 实际请求地址（验证失败时是用户名校验接口） |
| `http_status` | `int \| None` | 注册请求（或校验请求）的 HTTP 状态码 |
| `final_url` | `str \| None` | 跟随重定向后的最终地址（已去掉 query/fragment） |
| `encrypted_fields` | `tuple[str, ...]` | 实际加密的字段名（web 2 个 DES；unified 默认 4 个 AES：`password`/`passwordveri`/`realname`/`idcard`；`UNIFIED_SEND_REALNAME=False` 时 2 个） |
| `login_cookies` | `tuple[str, ...]` | 提交后 CookieJar 中的登录 Cookie **名字**（不含值） |
| `field_names` | `tuple[str, ...]` | 提交的字段名（不含值；web 首次提交不含 `chk_code`） |
| `captcha_attempts` | `int` | 实际执行的图形验证码轮数（`0` 表示没遇到/不需要验证码） |
| `verified` | `bool \| None` | 成功后是否用同会话访问 `u.4399.com` 复核到该账号（`None` = 无法判断，或 `verify=False` 未复核） |
| `proxy` | `str \| None` | 本次使用的代理（已把账号密码打码）；直连为 `None` |
| `elapsed` | `float` | 整个调用的耗时（秒） |

- `SubmitResult.to_dict()` 返回可 JSON 序列化的脱敏字典（`--json` 用的就是它）。
- `kind="throttled"`：服务端返回 `202` + 「请稍后再试~」等限流文案时，表示注册接口
  限流，**确定没有建号**。`submit_registration` 默认会整体退避重试 1 次
  （`throttle_retries=1`，首次等 `throttle_backoff=20` 秒，之后翻倍）；传
  `throttle_retries=0` 可关闭。注册请求本身不自动重试：web 注册 GET 用
  `RemoteSession.get_once()`，unified 注册 POST 也只尝试一次。
- `SubmitError`：参数/路径不合法。网络失败抛 `RemoteError` 子类；
  `captcha` 回调/外部识别命令失败抛 `CaptchaSolverError`。
- `unified` 的 `field_names` 在历史抓包的字段集下，默认是 **23 个**（含实名；
  `UNIFIED_SEND_REALNAME=False` 时 21 个）；`web` 首次提交 8 个，验证码重提交
  额外带 `chk_code`。实际字段数会随服务端返回的 hidden 域变化。
- `retry_policy` 作用于普通 GET（unified 拉表单、web 注册页/用户名校验/取
  encryptCode/验证码图/verifyCode）；**注册请求单次尝试、不自动重试**（web 注册 GET 用
  `get_once()`，unified 注册 POST 也只尝试一次；`throttled` 的整体重试除外）。

### CLI

```bash
# 调用即真实提交（仅限本人真实身份）
gen4399 submit --realname 张三 --idcard 460206194611192084
gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084      # web
gen4399 submit --form-path unified --realname 张三 --idcard 460206194611192084  # unified（子命令默认）

# 同一命令的其它选项
gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084 --qq 123456789
gen4399 submit --form-path unified --realname 张三 --idcard 460206194611192084

# 图形验证码
gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084 \
    --captcha-learn --captcha-dir ./captcha
gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084 \
    --captcha-cmd "tesseract stdin stdout -l eng --psm 8" --captcha-attempts 5
gen4399 submit --form-path unified --realname 张三 --idcard 460206194611192084 \
    --captcha-matcher

# 其它选项：JSON / 输出目录（--output 写 out/submit.json，0600）
gen4399 submit --realname 张三 --idcard ... --timeout 10 --json --output out/

# 批量身份（必须均为本人或已获授权；多于 1 个时 stderr 会警告）
gen4399 submit --profile-file ids.txt
```

- `--form-path` 可选 `web` / `unified`，**`submit` 子命令默认 `unified`**；
  legacy `--submit` 的 `--form-path` 默认是 `web`。
- **调用即真实提交**：`submit`（及 legacy `--submit`）会发送注册请求；
  提交前 stderr 只打印一句“即将真实提交”的提醒，不是确认门控。
- `--show-pii` 在注册成功时会在终端打印刚生成的密码（`--json` 仍脱敏）。
- `--offline` / `--no-verify` 只跳过 `prepare` 阶段的 `isExist.do` 查重；`web`
  提交时仍会调用浏览器同款的用户名校验，提交本身需联网。
- 多身份会依次提交；可用 `--min-interval` 控制间隔，`--json` / `--output` 汇总结果。
- 退出码：**0** 成功；**1** 被拒 / 未知 / 需要验证码（含验证码轮次用尽 /
  限流）；**2** 参数、网络或配置错误（含验证码命令失败）。
- 成功时输出会多一行「验证码轮次: N」（`captcha_attempts > 0` 时）。
- **注册成功但没记下密码？** 默认只打用户名；加 `--show-pii` 才会打印密码。
  要自动落盘保存账号请用 `scripts/make_account.py`（成功/unknown 时追加
  `accounts.json`，0600）。

legacy 模式同样可用（legacy 的 `--form-path` 默认是 `web`），验证码参数相同：

```bash
gen4399 --submit --realname 张三 --idcard 460206194611192084
gen4399 --submit --form-path unified --realname 张三 --idcard 460206194611192084
```

### 流程简述

```
web 路径
GET  https://web.4399.com/user/reg.php
  └─ 加载注册页（RemoteError 会被忽略，继续）
        ↓
GET  https://web.4399.com/user/?_c=reg&_a=checkUser&type=user&user=<登录名>&jsoncallback=<cb>&_=<ms>
  ├─ state=true  → 继续
  └─ state=false → kind="rejected"（不再发送注册 GET）
        ↓
GET  https://web.4399.com/user/?_c=login&_a=checkUser&user=<登录名>&jsoncallback=<cb>&_=<ms>
  └─ JSONP {state,data}，data = encryptCode
        ↓
encode_4399(password, encryptCode)  # DES/3DES-ECB + 零填充 + "0x"+hex
        ↓
GET https://web.4399.com/user/?_c=reg&jsoncallback=<cb>&<query>
  query 字段：cid=3000, login_name, login_password(密文), relogin_pwd(密文),
        qq, true_name, sfz, encrypt=1
        ↓
解析 JSONP {state, code, msg, validateState}
  state=true → success；code=200 → 图形验证码；code=360 → 手机验证码；
  限流 msg → throttled；其它 msg → rejected；否则 unknown
        ↓ code=200 且提供了 captcha 回调（最多 captcha_attempts 轮）
GET  https://web.4399.com/util/?_c=code&t=reg&_=<ms>   # image/png，绑定 WEBSESSION
        ↓
captcha(image_bytes) → code（空串则跳过 verifyCode，换图进入下一轮）
        ↓
GET  https://web.4399.com/user/?_c=reg&_a=verifyCode&jsoncallback=<cb>&code=<code>
  ├─ {"state":true}  → 通过
  └─ {"state":false} → 错误：换图重试
        ↓
重新 GET checkUser 取 encryptCode → 重新 encode_4399 → 重新组装 payload
        ↓
GET  https://web.4399.com/user/?_c=reg&jsoncallback=<cb>&…&chk_code=<code>（query 额外带 chk_code）
  └─ state=true + 登录 Cookie → success

unified 路径
GET  https://ptlogin.4399.com/ptlogin/regFrame.do
  ├─ 下发 USESSIONID Cookie（会话）
  └─ 解析 <form action> + 全部 hidden 隐藏域 + sec
        ↓
按 UNIFIED_DROP_FIELDS 剔除 13 个字段
        ↓
以剩余 hidden 为基线，覆盖 username / password / passwordveri
（并默认写入 realname / idcard；历史字段集下共 23 个字段，
 UNIFIED_SEND_REALNAME=False 时为 21 个）
        ↓
sec == "1" 时，用 AES 加密 password / passwordveri（默认再加 realname / idcard）
        ↓
POST <form action>（即 /ptlogin/register.do）
        ↓
解析结果：isAutoRegSuccess → <div id="Msg"> → 登录 Cookie → 验证码 →
跳转 → 限流 → info_page → unknown
（若响应带 captchaId 且提供了 captcha 回调，取图识别后带 inputCaptcha 重提交）
```

### 限制与成功判定

- **成功判定是启发式的**：`web` 主要看 JSONP `state=true` / `code` / `msg` / 登录 Cookie；
  `unified` 主要看 `isAutoRegSuccess` / `<div id="Msg">` / 登录 Cookie / 跳转 /
  `info_page` 等特征。`unknown` 不代表失败，**最终请以登录 https://u.4399.com/ 为准**。
- **unified 默认提交实名**（`UNIFIED_SEND_REALNAME=True`）：`realname`/`idcard`
  与密码一起 AES 加密，`encrypted_fields` 有 4 个；设为 `False` 可只提交
  用户名/密码（`encrypted_fields` 变 2 个）。改法：
  `configure(unified_send_realname=False)`，或直接改
  `gen4399.submit.UNIFIED_SEND_REALNAME = False`（运行期读取模块属性；
  用 `from gen4399.submit import UNIFIED_SEND_REALNAME` 重新赋局部名字不会生效）。
- **unified 成功页会回显明文密码**：库用 `_redact_text()` 把密码/身份证/姓名替换成
  `***` 后才写入 `message`，`SubmitResult.to_dict()` 与 CLI 输出都不含明文密码。
- **限定流**：`kind="throttled"` 是服务端明确限流，不会建号；`submit_registration`
  默认整体退避重试 1 次。注册请求本身不自动重试（web 注册 GET 用 `get_once()`，
  unified 注册 POST 也只尝试一次）。
- **web 用户名校验**：提交前会先 GET `/user/?_c=reg&_a=checkUser&type=user`；
  `state=true` 才继续。失败时返回 `kind="rejected"`、`endpoint` 是校验接口，
  `field_names` / `encrypted_fields` 为空，且不会发送注册 GET。
- **实名绑定限制**：见顶部说明；该文案无法区分「已绑定」与「实名不通过」。
- **两条路径的 PII 对比**：`web` 只有密码用 DES，`true_name`/`sfz` 明文在 GET
  query（URL/代理日志可见）；`unified` 的姓名/身份证与密码都走 AES-256-CBC，是两条
  路径里 PII 处理更好的那条。但 AES 口令/DES 算法都公开在前端 JS 中，**都不提供
  机密性保护**。
- **图形验证码**：库按协议取图 → 调调用方/内置识别器 → 校验/重提交；轮次用尽
  或未提供回调时返回 `captcha`。库内置识别器/自学习字库，仍不绕过风控。
- **注册后复核**：`verify=True`（默认）会在成功后用同一会话 GET `u.4399.com`，
  页面出现用户名记为 `verified=True`；明确未登录记为 `False`；无法判断为 `None`。
  传 `verify=False` 跳过。
- 结果对象不含明文密码、身份证或 Cookie 值；`final_url` 已去掉 query/fragment，
  服务端文案若回显密码/身份证/姓名会被替换为 `***`。

## 登录

拿账号密码换登录 Cookie，用来确认「这个号真的能登」：

```python
from gen4399 import login

r = login("myaccount", "mypassword")
r.ok          # True
r.kind        # 'success' / 'rejected' / 'captcha' / 'unknown'
r.cookies     # ('Pauth', 'Uauth', 'Xauth', ...)，只有名字
r.to_dict()   # 脱敏字典
```

```bash
gen4399 login myaccount --password 'mypassword'   # 不给 --password 会交互输入（不回显）
python scripts/make_account.py --verify-login   # 注册完自动登录复核
gen4399 batch --profile-file ids.txt --verify-login
```

协议：`POST https://ptlogin.4399.com/ptlogin/login.do?v=1`，
body 只有 `appId` / `username` / `password`（AES）/ `sec=1`；
**不要**把 `loginFrame.do` 的全套隐藏域一起回传，只发最小字段。
失败时页面里有 `<div id="Msg">密码错误</div>` 之类文案。登录 POST 也只发一次，
`retry_policy` 不作用于 POST。

`LoginResult` 的 cookie 名看 `_LOGIN_COOKIE_NAMES`：`Pauth`、`Pauths`、`Uauth`、
`Xauth`、`Puser`、`Pnick`、`Qnick`、`user_4399`、`ck_accname`、`ptusertype`。

## 批量注册编排

```python
from gen4399 import RegistrationProfile, run_batch, matcher_captcha_solver

summary = run_batch(
    [RegistrationProfile("张三", "460206194611192084")],
    path="unified",
    captcha=matcher_captcha_solver(),
    interval=45, jitter=30,
    output="accounts.json",          # 给了才落盘并启用断点续跑
    verify_login=False,
    max_failures=0,
)
summary.success, summary.failed, summary.by_kind()
```

```bash
# 调用即真实提交（每个身份都会发送注册请求）
gen4399 batch --profile-file identities.txt --form-path unified \
  --captcha-matcher --interval 45 --jitter 30 --max-failures 3 \
  --output-file accounts.json
```

- 每个身份独立 `prepare → submit`；身份顺序与传入顺序一致，不排序、不随机打乱。
- 代理池 + 随机 UA 让每个身份走不同出口（取决于 `TransportOptions` 配置）。
- `--interval/--jitter`：处理完一个身份后等待 `interval + U(0, jitter)`；默认 30s +
  0 抖动。
- `--max-failures N`：连续失败 N 次就中止（0 = 不中止）；成功会把连续失败计数清零。
- **调用即提交**：`gen4399 batch` / `run_batch()` 会为每个身份发送注册请求。
- **断点续跑**：CLI 用 `--output-file FILE` 传给 `run_batch(output=...)`（Python API
  直接传 `output="accounts.json"`），且文件里已有 `idcard_hash` 与当前身份一致、`ok`
  为真的记录时，才跳过该身份。**不传 `output`/`--output-file` 不会跳过任何身份**；
  跳过的身份计入 `summary.skipped`，不出现在 `items` 里。
- 给了 `output` 时，`kind` 为 `success` / `unknown` 的结果会在提交后立即追加到
  账号文件（含明文密码，0600）；其它结果不写。`verify_login=True` 的登录复核
  发生在落盘之后；复核失败会把该项标成 `kind="login_failed"` / `ok=False`，
  已写入的账号记录不会撤销。
- `--offline` 传给 `run_batch(verify_username=False)`，跳过 prepare 阶段的
  `isExist.do` 查重；`--output DIR` 另写汇总 `batch.json`（0600）。
- `--json` 输出汇总（总数/成功/失败/跳过/按 kind/用时/逐项）。

## 便捷脚本：每次运行获取一个账号

[scripts/make_account.py](scripts/make_account.py) 把「读身份 → 准备 → 提交 → 保存」
串成一次运行，**每次运行只处理一条身份、只提交一个账号**：

```bash
# 1) 身份文件（默认 ./sfz.txt；也可 --profile-file 指定）
printf '你的姓名|你的18位身份证号|你的QQ\n' > sfz.txt
chmod 600 sfz.txt

# 2) 运行即真实提交（仅限本人真实身份；成功/unknown 时追加到 accounts.json）
python scripts/make_account.py

# 其它：web 路径 / 输出文件 / JSON
python scripts/make_account.py --form-path web --output my_accounts.json
python scripts/make_account.py --json

# 排查 unknown/rejected：保存 4399 的脱敏响应（status/URL/可见文本/常见原因）
python scripts/make_account.py --diagnose
python scripts/make_account.py --diagnose --response-file resp.html

# 图形验证码（参数与 gen4399 submit 相同）
python scripts/make_account.py --form-path web --captcha-learn
python scripts/make_account.py --form-path web \
    --captcha-cmd "tesseract stdin stdout -l eng --psm 8" --captcha-attempts 5
```

- 默认 `--form-path unified`、`--profile-file sfz.txt`、`--output accounts.json`。
- 无效行默认**跳过**并打印行号（最多展示 5 个），继续用有效身份；
  `--strict` 改为遇错立即退出；多行文件可用 `--index N` 指定第 N 条有效身份。
- 成功或被判定为 `unknown` 时会打印用户名和**明文密码**并追加到 `accounts.json`
  （0600，含明文密码）。`--json` 也会包含 `password` 字段；
  请妥善保管，不要把输出贴到聊天/日志。
- `unknown` 表示服务端结果不确定，请先登录 https://u.4399.com/ 确认，
  **不要立即重跑**。
- `--diagnose` 会分析本次提交的响应：把脱敏后的响应写到文件（默认 0600），
  并识别 4399 的「4399提示」空壳页（`info_page` / `oauthValidation` / `fingerprint2`）。
- `--verify-login` 在注册成功后用账号密码登录复核，失败只打印复核结果，不改变退出码。
- 退出码：0 成功；1 被拒/验证码/被限流/结果未知；2 参数/网络/配置错误。
- 脚本不会循环、不会额外重试注册请求；每次运行都是一个独立的新账号准备流程。

## CLI

2.0 起提供两种用法，旧 flag 模式保留兼容；`submit`、`account`、`fetch`、
`available`、`form`、`prepare`、`profile`、`rules`、`version` 等都有子命令。

```bash
# 子命令（推荐）
gen4399 generate -n 20 -c 5
gen4399 check password "Abc12345"
gen4399 account --offline -c 3
gen4399 form fields web
gen4399 prepare --profile-file ids.txt --json
gen4399 profile check --profile-file ids.txt
gen4399 submit --realname 张三 --idcard ...         # 调用即提交（默认 unified）
gen4399 submit --form-path web --realname 张三 --idcard ...   # web 路径
gen4399 rules
gen4399 version
gen4399 login myaccount --password 'mypassword'
gen4399 batch --profile-file ids.txt                # 调用即提交（每个身份）
gen4399 accounts stats --file accounts.json

# 旧 flag 模式（与 1.x 兼容）
gen4399 -n 20 -c 5
gen4399 --check "Abc12345"
gen4399 --submit --realname 张三 --idcard ...                        # legacy 默认 web
gen4399 --submit --form-path unified --realname 张三 --idcard ...
```

### 子命令

| 子命令 | 作用 |
|---|---|
| `generate` | 生成密码/用户名（`--kind password\|username`；`--verify` 对用户名在线查重；不支持 `--offline`） |
| `check` | 校验（`check password VALUE` / `check username NAME`） |
| `account` | 生成账号+密码，`-c N` 批量（默认在线查重；`--no-verify` / `--offline` 跳过） |
| `fetch` | 取服务端分配账号（`fetch [COUNT]`；`--offline` 会报错） |
| `available` | 查询用户名可注册性（`--offline` 会报错） |
| `form fields/check/build` | 表单字段 / 本地校验 / 填表清单（`form fields` 的 path 与 check/build 的 `--form-path` 默认 `web`） |
| `prepare` | 一键准备注册数据（只准备，不提交；`--form-path` 默认 `web`） |
| `submit` | 准备并提交注册（调用即提交；`--form-path` 默认 `unified`；支持验证码选项） |
| `profile check` | 校验身份 txt（默认 `./sfz.txt`） |
| `login` | 用账号密码登录 4399（`--password` 不给则交互输入；`--output DIR` 写 `login.json`） |
| `batch` | 多身份批量注册编排（调用即提交；`--output-file FILE` 启用落盘/续跑；`--offline` 跳过 prepare 阶段查重） |
| `captcha` | `label` / `fetch` / `bench` / `solve`：web 验证码字库工具（`fetch` 读取 `--timeout/--retries`，用 `--interval` 控制节奏） |
| `accounts` | `list` / `stats` / `export` / `check` / `dedupe`：本地账号文件运维（`check` 读取 `--timeout/--retries`，用 `--delay` 控制节奏；五个二级命令都支持 `--json`；`dedupe` 总是原地重写文件，`--json` 输出 `{before, after, removed}`） |
| `rules` | 打印内置规则版本与来源 |
| `version` | 打印版本 |

### 常用选项

| 参数 | 说明 |
|---|---|
| `--json` | 机器可读输出（各命令按需提供） |
| `--offline`（`--no-verify` 是同一开关，仅部分命令提供） | 跳过 prepare 阶段的 `isExist.do` 查重；`fetch`/`available` 会拒绝；`submit`/`batch` 跳过 prepare 阶段查重（web 提交仍做用户名校验）；`generate` 没有该选项且 `--verify` 仍联网 |
| `--output DIR` | 结果写成 JSON 文件（0600）；不同命令写 `generated.json`、`bundle-XX.json`、`account-XX.json`、`submit.json`、`form-fields.json`、`fetched-usernames.json`、`availability.json`、`login.json`、`batch.json` 等。legacy `--check` / `--check-form` / `--form-fields` 接受但不写 |
| `--password-length` / `--username-length` | 明确区分两种长度 |
| `--retries` / `--retry-delay` / `--max-total-timeout` | 远程重试与总预算（只在给了这些选项时构造策略）；`accounts check` / `captcha fetch` 同样读取 |
| `--min-interval` | 批量远程调用之间的间隔（秒）；只在 `prepare` / `submit` / `account` 以及生成用户名且带 `--verify` 的 `generate` 中 sleep。`batch` 用 `--interval/--jitter`；`accounts check` 用 `--delay`；`fetch` / `login` / `captcha fetch` 等不使用它 |
| `--show-pii` | 显示明文身份证/密码/姓名/QQ（会打印警告）；`submit` 只在成功后打印密码 |
| `--rules-version` | legacy 模式打印内置规则快照版本 |
| `-v/--verbose` | legacy 模式的调试日志；**子命令模式不支持**（写在子命令前会按 legacy 解析，写在子命令后会报未知参数） |

```bash
python -m gen4399                            # 生成 1 个 16 位密码
python -m gen4399 -n 20 -c 5
python -m gen4399 -p lg -s gz -n 20
python -m gen4399 -u                         # 生成账号名
python -m gen4399 -u -n 16 -c 3
python -m gen4399 --check "Abc12345"         # 退出码 0/1
python -m gen4399 --check-username "abc12345"
python -m gen4399 --entropy -p abc           # 只算熵
python -m gen4399 --fetch-username           # 取服务端分配账号
python -m gen4399 --fetch-username 3 -p u    # 批量 + 前缀
python -m gen4399 -u --verify                # 本地生成 + 在线查重
python -m gen4399 --account                  # 账号名+密码，默认查重
python -m gen4399 --account --no-verify -n 20 --username-length 10
python -m gen4399 --form-fields web           # 查看注册表单字段
python -m gen4399 --form-fields unified
python -m gen4399 --check-form NAME PW --realname 张三 --idcard 460206194611192084
python -m gen4399 --build-form NAME PW --realname 张三 --idcard ... --show-pii
python -m gen4399 --prepare --realname 张三 --idcard 460206194611192084 -p u -s gz
python -m gen4399 --prepare --no-verify --profile-file ids.txt   # 批量
python -m gen4399 --check-available "abc12345"
python -m gen4399 submit --realname 张三 --idcard ...              # 调用即提交（子命令默认 unified）
python -m gen4399 submit --form-path web --realname 张三 --idcard ...
```

- `-n` 在 legacy 模式下的含义：普通密码生成时是密码长度；`-u` 时作用于账号名；
  `--account` / `--prepare` 时作用于密码长度。子命令里用 `--password-length` /
  `--username-length` 更清楚。
- legacy 模式多个动作同时给时**不做互斥校验**，按固定优先级取一个执行；请一次只给一个动作。
- `--show-pii` 让 `--build-form` 显示完整身份证号/密码/姓名/QQ；默认会遮身份证、密码、姓名、QQ。
- 远程命令失败统一退出码 **2**；校验失败退出码 **1**；`submit` 的 **1** 表示
  被拒/未知/需要验证码，**0** 表示成功。
- 安装后可直接用 `gen4399` 命令；也可 `python -m gen4399`。

## 当前实现注意事项（源码核对）

下面这些是当前 CLI/库的实际行为或已知边界，不是设计承诺：

- **`--min-interval`**：只在 `prepare` / `submit` / `account` 与生成用户名且带
  `--verify` 的 `generate` 中生效；`batch` 用 `--interval/--jitter`。
- **`generate`**：子命令没有 `--offline`；legacy 的 `--offline` 也不会阻止
  `-u --verify` 联网；`--verify` 会联网；批量未启用 `unique`。
  `--account` 生成多套账号时也没有跨账号去重。
- **`--account` / `make_account.py`**：会直接打印/保存明文密码，没有 `--show-pii`
  门控；这是它们生成凭据的用途。
- **打码边界**：`RegistrationBundle` 的默认打码现在遮姓名与 QQ；`username` 仍是
  明文。`--account` / `make_account.py` 的明文密码仍需自行处理。
- **子命令 `-v/--verbose`**：子命令模式不可用；`-v` 写在子命令前会被当成 legacy
  参数，写在子命令后会报未知参数。legacy 模式 `-v` 可用。
- **`--output`**：legacy `--check` / `--check-form` / `--form-fields` 接受但不写。
  其它命令写 0600 JSON（内容可能含明文密码，见上）。
- **unified 验证码重提交**：`_captcha_retry_payload()` 只显式回填
  `username`/`password`/`passwordveri`，实名字段取决于响应页 hidden。
- **`batch --verify-login`**：库层登录复核不带 `transport` / `timeout` / 重试策略。
- **legacy 多动作**：`--check`、`--prepare`、`--submit` 等同时给时不做互斥校验，
  按固定优先级取第一个执行。

完整的源码核对清单见 [docs/project-overview.md](docs/project-overview.md) 第 10 节。

## 安全与合规

- **准备与提交分开**：库不会自行提交；`prepare` / `prepare_registration()` /
  `form build` 只准备数据。显式调用 `submit_registration()`，或运行
  `gen4399 submit` / `gen4399 batch` / `scripts/make_account.py`，会直接发送
  注册请求；调用前请确认身份与协议。`web` / `unified` 两条路径都支持。
- **实名信息默认提交**：`UNIFIED_SEND_REALNAME=True`，`realname`/`idcard` 与
  `password`/`passwordveri` 一起 AES-256-CBC 加密。想只提交用户名/密码时用
  `configure(unified_send_realname=False)` 或设置模块属性。
- **只使用本人真实身份**：请使用本人、未绑定过 4399 的真实身份信息；使用他人
  身份可能违法，也违反 4399 用户协议；不要批量注册他人账号。
- **PII 流向**：真实提交只把字段发往 4399 官方端点（`ptlogin.4399.com` /
  `web.4399.com`）；`unified` 的 AES 与 `web` 的 DES 算法/口令都公开在前端 JS 中，
  **都不提供机密性保护**。`web` 路径的 `true_name`/`sfz`（以及 `login_name`/`qq`）
  是明文 GET query（URL/代理日志可见）。
- **代理会改变 PII 的信任边界**：`--proxy` / `--proxy-file` 会把请求转给第三方代理；
  只在完全信任的代理上使用。
- **注册请求单次**：web 注册 GET 用 `RemoteSession.get_once()`、unified 注册 POST
  也只尝试一次（`throttled` 除外）；超时后先用登录确认，不要立即重跑。
- **PII 打码范围**：`RegistrationBundle.masked_fields()` / `to_dict(False)` / `repr()`
  与 `--build-form` 默认遮身份证、密码、姓名、QQ；`username` 仍是明文。
  命令行 `--account` 与 `make_account.py` 会打印/保存明文密码。写日志/贴图前
  请自行处理；详见 [SECURITY.md](SECURITY.md)。
- 身份文件建议 `chmod 600`（库会对过宽权限给出警告）；`--show-pii` /
  `--output --show-pii` 会输出明文，注意屏幕共享与日志。
- 远程接口有频率限制：使用各命令对应的节奏参数（`--min-interval` / `--interval` /
  `--delay`）、不要高频轰炸；库重试已带抖动与封顶。
- `repr()` / `SubmitResult.to_dict()` / `LoginResult.to_dict()` 默认脱敏，不会带出
  密码、身份证号或 Cookie 值；但身份文件解析失败的报错可能带原始行文本（含身份证号），
  贴日志前请自行检查。
- 文档与测试中的身份证号均为**测试夹具**（非真实个人信息），请勿用于真实注册。
- 当前仓库只保留纯 Python 实现；变更历史见 [CHANGELOG.md](CHANGELOG.md)。

## FAQ

常见问题（密码能否预校验、fetch 为什么限流、prepare 与 submit 的区别、
验证码怎么办、实名信息怎么关、批量落盘/续跑限制……）见 [docs/faq.md](docs/faq.md)。

## 规则来源

- 4399 前端 `validation.js` 的 `CheakPWD()` / `CheakUsername()` / `CheckRealname()` /
  `__checkIdcard()`
- `https://web.4399.com/user/reg.php` 注册页与其 `web_reg.js` / `action.js`
  （`encode_4399` DES 加密）
- `https://u.4399.com/register.html`（ptlogin 统一注册面板）
- `https://ptlogin.4399.com/ptlogin/regFrame.do`（注册表单与分配账号接口）

密码：长度 6~20、只允许字母和数字、不能纯数字 / 纯小写 / 纯大写。
用户名：长度 6~20、只允许字母和数字、允许纯数字。

## 开发

```bash
pip install -e ".[dev]"
python -m pytest                                   # 测试
python -m coverage run --branch -m pytest -q && python -m coverage report
ruff check .                                       # lint
python -m pytest --doctest-modules gen4399 -q      # 文档示例
mypy gen4399                                       # 类型检查（CI 中为观察项）
python scripts/verify_rules.py                     # 4399 规则冒烟检查（联网 GET）
python -m build && python -m twine check dist/*    # 打包检查
```

`pyproject.toml` 里 `[tool.coverage.report] fail_under = 90`，CI 用
`coverage run --branch -m pytest` + `coverage report` 检查阈值；实际覆盖率以你
运行上述命令时的输出为准。CI 配置在 `.github/workflows/ci.yml`（3.14 矩阵）
与 `.github/workflows/python.yml`（3.14 测试 + 离线自检）。

版本历史见 [CHANGELOG.md](CHANGELOG.md)，许可证为 [MIT](LICENSE)。
项目全貌（架构、规则、API、质量与已知限制）见 [docs/project-overview.md](docs/project-overview.md)。
