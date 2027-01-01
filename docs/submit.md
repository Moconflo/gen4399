# 提交注册协议与用法（web / unified）

本文记录 gen4399 的真实注册提交流程，**以实现为准**。协议细节来自对 4399 公开
注册页与前端 JS 的分析；项目早期（2026-11）做过抓包与建号记录，本文把它们
标注为**历史记录**——它们只代表当时的 4399 服务端与当时的代码版本，不是当前
版本的保证。

> **历史记录（2026-11-07 / 2026-11-08）**：当时 web 与 unified 两条路径都曾真实
> 建号成功；web 走通了图形验证码全流程，unified 在按 `UNIFIED_DROP_FIELDS`
> 剔除隐藏域后建号成功。项目早期还记录过「已用于实名绑定的身份证再次注册被
> 服务端拒绝，`msg="姓名身份证不匹配"`」；该文案与「实名信息本身不通过」相同，
> 本库无法仅凭响应区分。历史账号名、密码、Cookie 值与抓包大小不再写入文档。

> **当前边界**：图形验证码必须由调用方提供 `captcha` 回调，或使用库内置的
> 识别器（60×30 模板识别器 / web 自学习字库）与人工/外部命令回调；库按协议
> 取图、识别、校验/重提交，不绕过风控。
> 请只使用**本人**、未绑定过 4399 的真实身份信息，并遵守 4399 用户协议；
> 不要批量注册他人账号。

## 0. 两条路径对比

| | `web`（web.4399.com 用户中心） | `unified`（ptlogin 统一注册） |
|---|---|---|
| 注册页 | `https://web.4399.com/user/reg.php` | `https://u.4399.com/register.html` / 弹窗 |
| 提交接口 | `GET https://web.4399.com/user/?_c=reg`（JSONP；字段在 query） | `POST https://ptlogin.4399.com/ptlogin/register.do` |
| 前置请求 | `GET /user/reg.php` → `GET /user/?_c=reg&_a=checkUser&type=user` 校验用户名 → `GET /user/?_c=login&_a=checkUser` 取 `encryptCode` | `GET /ptlogin/regFrame.do` 取隐藏域/Cookie |
| 密码加密 | `encode_4399()`：DES/3DES-ECB + 零填充 + `0x`+hex | `encrypt_aes()`：AES-256-CBC（CryptoJS 口令模式） |
| 其他 PII | `true_name` / `sfz` **明文**在 GET query（URL/代理日志可见） | 默认 `realname`/`idcard` 一起 **AES 加密**（`UNIFIED_SEND_REALNAME=True`） |
| 响应格式 | JSONP `{state, code, msg, validateState}` | HTML（`<div id="Msg">` / `isAutoRegSuccess` / Cookie） |
| 本库加密字段 | `login_password`、`relogin_pwd`（DES） | 默认 `password`、`passwordveri`、`realname`、`idcard`（AES） |
| 图形验证码 | `code=200` → 取图/识别/`verifyCode`/带 `chk_code` 重提交 | 响应重渲染出 `inputCaptcha` + `captchaId` 时取图/识别/带 `inputCaptcha` 重提交 |
| 库内置识别器 | web 150×45 自学习字库（`--captcha-learn`） | 60×30 模板识别器（`--captcha-matcher`） |
| 当前默认路径 | `prepare_registration()` 默认 `web`；legacy `--submit` 默认 `web` | `submit` 子命令 / `batch` / `make_account.py` 默认 `unified` |

> **PII 取舍**：`web` 路径的密码只有页面同款 DES（公开算法，无现代机密性），
> 姓名/身份证是明文放在 GET query（URL；可能进入服务端/代理日志）。`unified` 路径的
> 姓名/身份证与密码都走 AES-256-CBC，**PII 处理相对更好**；但 AES 口令公开
> 在前端 JS 中，AES 本身同样不构成机密性保护。两条路径的真实提交都由调用方
> 显式触发（调用 API 或运行 submit 类命令即发送注册请求）；`prepare_registration()`
> 只准备数据，不提交。

---

## 1. web 路径

### 1.1 流程

| 步骤 | 请求 | 作用 |
|---|---|---|
| 1 | `GET https://web.4399.com/user/reg.php` | 加载注册页（RemoteError 会被忽略，继续后续步骤） |
| 2 | `GET https://web.4399.com/user/?_c=reg&_a=checkUser&type=user&user=<登录名>&jsoncallback=<cb>&_=<ms>` | 提交前用户名校验（浏览器 `validateUser` 调用）；`state=true` 才继续，否则 `kind="rejected"` |
| 3 | `GET https://web.4399.com/user/?_c=login&_a=checkUser&user=<登录名>&jsoncallback=<cb>&_=<ms>` | 返回 JSONP `{state,data,url}`；`data` 是密码加密 key（`encryptCode`） |
| 4 | 本地 `encode_4399(password, data)` | 分别加密 `login_password` / `relogin_pwd` |
| 5 | `GET https://web.4399.com/user/?_c=reg&jsoncallback=<cb>&cid=3000&…` | 注册请求；表单字段全部在 query（见 1.3），响应 JSONP |
| 6 | 解析 `{state, code, msg, validateState}` | 成功/验证码/失败判定（见 1.4） |
| 7 | 若 `code=200`：`GET https://web.4399.com/util/?_c=code&t=reg&_=<ms>` | 取图形验证码图片，并绑定当前会话 |
| 8 | 调用方/内置识别器识别 → `GET .../_a=verifyCode&code=<code>&jsoncallback=<cb>&_=<ms>` | `{"state":true}` 表示验证码通过；`{"state":false}` 表示错误 |
| 9 | 验证通过后：重新 `GET _c=login&_a=checkUser` 取 `encryptCode` → 重新 `encode_4399` → 重新组装 payload 并加 `chk_code=<code>` → `GET /user/?_c=reg&jsoncallback=<cb>&…` | 带验证码重提交；成功后返回 `state=true` 并下发登录 Cookie |

浏览器注册请求本身是 **JSONP GET**，所有字段都在 URL query 里。本库现在也与浏览器
一致，用 `GET /user/?_c=reg&jsoncallback=<cb>&<query>` 提交（`jsoncallback` 由
`jsonp_callback()` 生成）；`cid` 固定 `3000`。字段因此会出现在 URL 中，不能像把
数据放在请求体那样避免 URL 日志（见第 4 节）。

用户名校验失败时，`submit_web()` 直接返回 `kind="rejected"`，`endpoint` 是
`WEB_VALIDATE_USER_API`（用户名校验接口），`field_names` / `encrypted_fields` 为空，
**不会发送注册 GET**。

会话要点：验证码图、`verifyCode`、重提交**必须在同一个会话**里（CookieJar 中带
`WEBSESSION`），否则服务端不认这张验证码。`submit_registration()` 的 web 流程
全程复用同一个 `RemoteSession`；验证码图只在服务端返回 `code=200` 时才获取。

### 1.2 `encode_4399()`（DES/3DES）

4399 web 注册页 `action.js` 中的实现语义（本库用纯标准库实现于
`gen4399/_des.py`）：

```
明文 = encodeURIComponent(value)          # UTF-8 百分号编码
     → NUL 补齐到 8 字节倍数（已对齐则不变）
key  = encryptCode ASCII 字节：
       ≤8 字符 → DES，NUL 补齐到 8
       >8 字符 → 3DES-EDE，截断/补齐到 24（16 字符时第三段全 0）
加密 = ECB
输出 = "0x" + 小写 hex
```

可验证的向量：

- `encode_4399("Abc123456", "5c43e3")` → `0xfc88a0c93a204a36f741ec06e0e7db05`
- `encode_4399("abc123", "5c43e3")` → `0x0aeb285e9ebdec9a`
- `encode_4399("A1b2C3d4", "0123456789abcdef")` → `0x5f7f0a3c852c28f8`

这不是保密方案：DES/3DES 已过时，`encryptCode` 也是服务端下发的协议 key；
仅用于构造 4399 期望的表单字段。空明文按 JS 行为返回 `"0x"`；`key` 含非 ASCII
字符会抛 `DesError`；`key` 为空会抛 `ValueError`。

### 1.3 提交字段（GET query）

| 字段 | 本库取值 | 说明 |
|---|---|---|
| `cid` | `3000` | 页面固定 hidden 值 |
| `login_name` | `bundle.username` | 6~20 位字母数字 |
| `login_password` | `encode_4399(bundle.password, encryptCode)` | DES/3DES 密文 |
| `relogin_pwd` | 同上 | 确认密码，与密码用相同 key 独立加密 |
| `qq` | `bundle.qq or ""` | 选填，用于找回 |
| `true_name` | `bundle.realname` | **明文**（GET query） |
| `sfz` | `bundle.idcard` | 18 位身份证，**明文**（GET query） |
| `encrypt` | `1` | 表示密码为密文 |
| `chk_code` | 验证码文本 | **只在验证码重提交时出现**；首次提交不带 |
| `jsoncallback` | `gen4399reg_*` | 与字段一起放 query，服务端据此返回 JSONP |

> 浏览器端的协议勾选框 `agree` 没有 `name`，不会随表单提交；本库同样不发。
> 注意：`prepare_registration()` 的 `bundle.fields` 是**表单定义字段**（含
> `agree`），不是这里的注册请求 payload；`SubmitResult.field_names` 才是实际提交
> 字段名。
>
> `SubmitResult.field_names` 记录的是首次提交的字段名，通常不含 `chk_code`
> （重提交的 payload 才追加它）。

### 1.4 响应判定（JSONP）

本库 `_classify_web_response()` 的判定顺序：

| 顺序 | 条件 | `kind` | `ok` |
|---|---|---|---|
| 1 | `state == true` | `success` | `True`（`validateState` 非 `2` 时在 message 里提示） |
| 2 | `code == 200` | `captcha` | `False`（图形验证码；传了 `captcha` 回调则走 1.5 重试） |
| 3 | `code == 360` | `captcha` | `False`（手机验证码错误，需人工处理，不自动重试） |
| 4 | `msg` 命中限流文案 | `throttled` | `False` |
| 5 | `msg` 非空 | `rejected` | `False`（message 为服务端文案） |
| 6 | 提交后出现登录 Cookie | `success` | `True` |
| 7 | 其它 / 响应不是 JSONP | `unknown` | `False`（注册 GET 已发出，结果不确定） |

补充说明：

- 只有 `code == 200` 会触发图形验证码重试；`360` 是手机验证码，本库不处理。
- `state == false` 且 `code == 200` 时，`SubmitResult.kind` 为 `captcha`；
  未提供 `captcha` 回调就直接返回，不重试。
- 非 JSONP 响应（例如 HTML 错误页）会让注册请求结果无法解析，记为 `unknown`，
  并附带页面可见文本摘要（已脱敏）。
- 限流判定复用 `_THROTTLE_RE`：`请稍后再试`、`稍后再试`、`操作过于频繁`、
  `访问频繁`、`lastFalse limit` 等。

历史抓包（2026-11-08，仅作当次证据；请求行按当前 GET 结构重写，响应对应历史抓包）：

```text
GET https://web.4399.com/user/?_c=reg&jsoncallback=gen4399reg_<cb>&cid=3000&login_name=<账号>&login_password=0x…&relogin_pwd=0x…&qq=&true_name=<姓名>&sfz=<测试夹具>&encrypt=1
→ 200 application/javascript
  gen4399reg_<cb>({"state":false,"code":200,"msg":"注册异常，需校验验证码"})
```

非法用户名的历史响应形如 `{"state":false,"code":100,"msg":"用户名只能为6~20位的
字母数字组合"}`。这些样本不代表当前服务端的固定响应。

### 1.5 图形验证码协议

首次注册 GET（`/user/?_c=reg`）常返回：

```json
{"state": false, "code": 200, "msg": "注册异常，需校验验证码"}
```

这表示服务端要求**图形验证码**（风控），必须按顺序完成下面 4 步，且全程同一会话：

| 步骤 | 请求 | 说明 |
|---|---|---|
| 1. 取图 | `GET https://web.4399.com/util/?_c=code&t=reg&_=<毫秒时间戳>` | 返回图片（历史记录为 `image/png`、150×45）；响应绑定 `WEBSESSION`，必须与后续请求同会话 |
| 2. 校验 | `GET https://web.4399.com/user/?_c=reg&_a=verifyCode&jsoncallback=<cb>&code=<识别结果>&_=<毫秒>` | JSONP：`{"state":true}` = 通过；`{"state":false}` = 错误（可带 `msg`） |
| 3. 重新取 key + 重新加密 | `GET /user/?_c=login&_a=checkUser&user=<登录名>&jsoncallback=<cb>&_=<毫秒>` → 本地 `encode_4399(password, 新 encryptCode)` | 浏览器验证码通过后会重新走 `submitForm`；重新取 `encryptCode` 并重新加密 `login_password`/`relogin_pwd` |
| 4. 重提交 | `GET https://web.4399.com/user/?_c=reg&jsoncallback=<cb>&…&chk_code=<识别结果>`，query 在 1.3 字段基础上加 `chk_code=<识别结果>` | 成功后返回 `state=true` 并下发登录 Cookie |

`CaptchaSolver` 接口：

```python
CaptchaSolver = Callable[[bytes], str]   # 入参：验证码图片原始字节；返回值：识别文本
```

- `submit_registration(..., captcha=solver, captcha_attempts=3)`。
- `captcha_attempts` 默认 `3`，必须 `>= 1`；每一轮都**重新取图**。
- 识别结果为空串 → 跳过 `verifyCode`，直接进入下一轮（仍消耗一轮）。
- `verifyCode` 不通过 → 重新取图，进入下一轮。
- `verifyCode` 通过 → **重新取 `encryptCode`、重新加密、重新组装 payload**，再带
  `chk_code` 的 GET 重提交；若服务端仍返回 `code=200`，继续下一轮。
- 实际轮次写入 `SubmitResult.captcha_attempts`；成功后 message 形如
  「web 注册成功（第 N 轮验证码后通过；…）」。
- 未提供 `captcha` 回调且服务端要求验证码：`kind="captcha"`，message 提示
  「请通过 `captcha=` 传入识别回调」，**不会**自动重试。
- 轮次用尽仍为 `code=200`：`kind="captcha"`，message 形如
  「图形验证码 N 轮仍未通过（最后提示：…）」。
- web 路径每轮识别结果会通过 solver 的 `feedback(image, code, accepted)`（若存在）
  回传；自学习字库据此把通过的字形写入字库。unified 路径没有 verifyCode 这一步，
  不会调用 `feedback`。

**现成的回调实现**（`gen4399._captcha` / `gen4399.captcha_web`）：

| 函数 | 作用 |
|---|---|
| `prompt_captcha_solver(directory=None, zoom=1)` | 把每轮图片存成 0600 的 PNG，在终端提示人工输入；`zoom>1` 用 ImageMagick 放大 |
| `command_captcha_solver(command, timeout=30.0)` | 调外部命令：图片从 stdin 传入，stdout 第一行作为结果；超时/非 0 退出抛 `CaptchaSolverError` |
| `matcher_captcha_solver()` | 内置 60×30 模板识别器（25 个手扣字形模板）；需要本机 ImageMagick 解码 |
| `learning_captcha_solver(bank_path=None, prompt=None)` | web 150×45 自学习字库（骨架化 + 24×32 归一化 + chamfer 最近邻，含 ±1 平移）；`prompt` 为把握不足时的回退 |
| `auto_captcha_solver(prompt_fallback=True, timeout=30.0)` | 内置识别器 → 本机 OCR（`tesseract`）→ 人工输入 |
| `save_captcha_images(solver, directory)` | 给任意 solver 套一层「识别前先把图片存到目录」 |
| `make_solver(prompt=…, command=…, directory=…, auto=…, matcher=…, zoom=…, learn=…)` | 按 CLI 参数组合出 solver（都不给时返回 `None`） |

- **库内置识别器与自学习字库**：`matcher_captcha_solver()` 只接受 60×30；
  `learning_captcha_solver()` 用于 web 150×45；两者字形不通用。
- `default_bank_path()` 是 `~/.gen4399/web_captcha_bank.json`；用户字库不存在时，
  `WebCaptchaBank()` 会把随库种子 `gen4399/_web_captcha_seed.json`
  （实际为 **29 个字符、414 个字形样本**）读进内存作为初始样本，但 `path` 仍指向
  用户字库，`save()` / `feedback()` 写用户字库而不是包内种子。
  自定义 `bank_path` 不存在时不会自动加载种子。每个字符最多保留 12 个样本。
- `make_solver()` 的优先级：`learn` > `command` > `matcher` > `auto` > `prompt`；
  `learn` 分支在交互终端下会自动用人工输入兜底，并可通过 `command` / `prompt`
  显式指定回退。
- 库内置识别器依赖本机 ImageMagick（`magick` / `convert`）解码图片；
  OCR 回退依赖本机 `tesseract`。没有这些工具时用 `--captcha-prompt` 人工输入或
  `--captcha-cmd` 指定外部识别命令即可。

**CLI 参数**（`gen4399 submit`、legacy `--submit`、`batch`、`scripts/make_account.py` 都有）：

| 参数 | 说明 |
|---|---|
| `--captcha-prompt` | 每轮保存图片 + 人工输入（`prompt_captcha_solver`） |
| `--captcha-auto` | 内置识别器 → 本机 OCR 存在则用 → 否则人工输入（`auto_captcha_solver`） |
| `--captcha-cmd CMD` | 外部命令识别（`command_captcha_solver`；命令经 `shell=True` 执行，不要拼接不可信输入） |
| `--captcha-matcher` | 内置 60×30 模板识别器（`matcher_captcha_solver`） |
| `--captcha-learn [BANK]` | web 150×45 自学习字库（`learning_captcha_solver`）；不给 BANK 用默认路径 |
| `--captcha-dir DIR` | 保存每轮验证码图片（0600）；单独给**不会**识别，需配合其他识别方式 |
| `--captcha-zoom N` | 人工识别/落盘时放大 N 倍（需 ImageMagick；unified 的 60×30 建议 6~8） |
| `--captcha-attempts N` | 最多重试轮数，默认 3；必须 >= 1 |

- 不传任何验证码参数时，CLI 遇到需要验证码的响应会以 `kind="captcha"` 结束
  （退出码 1），并提示可加 `--captcha-prompt` / `--captcha-cmd` 等。
- 外部识别命令失败（超时/非 0 退出）抛 `CaptchaSolverError`（`Gen4399Error` 子类），
  CLI 退出码 **2**。
- 成功时 CLI 额外打印「验证码轮次: N」（仅 `captcha_attempts > 0`）。
- **注册后复核**：`verify=True`（默认）会在成功后用同一会话 GET
  `https://u.4399.com/`，页面里出现用户名 → `SubmitResult.verified=True`；
  明确未登录 → `False`；拿不到页面/无法判断 → `None`。`verify=False` 可跳过。
- **限流**：服务端返回限流文案（常见 `202` + 「请稍后再试~」）→ `kind="throttled"`，
  表示没有建号；`submit_registration` 默认整体退避重试 1 次，见第 4 节。
- 验证码图只在需要时（`code=200` / 带 `captchaId` 的响应）才获取。

**历史抓包（2026-11-08，脱敏）**：

```text
GET https://web.4399.com/util/?_c=code&t=reg&_=<毫秒>
→ 200 image/png（历史记录为 150×45）

GET https://web.4399.com/user/?_c=reg&_a=verifyCode&jsoncallback=gen4399vc_<cb>&code=<code>&_=<毫秒>
→ 通过：gen4399vc_<cb>({"state":true})
→ 错误：gen4399vc_<cb>({"state":false})

GET https://web.4399.com/user/?_c=reg&jsoncallback=gen4399reg_<cb>&…&chk_code=<code>
→ 200 application/javascript
  gen4399reg_<cb>({"state":true,"code":300,"msg":"","validateState":"2","toUrl":"/hall.html"})
  Set-Cookie: Puser=…; Pauth=…; Pauths=…; Pnick=…; ck_accname=…（值不记录）
```

这些是当次历史响应；当前判定不绑定具体 `code=300` / `validateState="2"`，只按
1.4 的规则分类。

---

## 2. unified 路径

### 2.1 端点与流程

| 步骤 | 请求 | 作用 |
|---|---|---|
| 1 | `GET https://ptlogin.4399.com/ptlogin/regFrame.do?…` | 取注册表单 HTML；下发会话 Cookie（历史记录为 `USESSIONID`，域 `4399.com`）与风控埋点 |
| 2 | 解析表单 | 取 `<form action>`、全部 `type=hidden` 隐藏域、`sec` 开关 |
| 3 | **过滤隐藏域** | 按 `UNIFIED_DROP_FIELDS` 剔除 13 个字段（见 2.3） |
| 4 | 组装字段 | 以剩余 hidden 为基线，覆盖 `username`/`password`/`passwordveri`，写入 `appId`/`level`/`sec`；`UNIFIED_SEND_REALNAME=True` 时再写入 `realname`/`idcard` |
| 5 | 加密 | `sec == "1"` 时用 AES 加密 `password` / `passwordveri`（默认再加 `realname`/`idcard`） |
| 6 | `POST <form action>`（通常即 `https://ptlogin.4399.com/ptlogin/register.do`） | `application/x-www-form-urlencoded`，带同一会话 Cookie |
| 7 | 解析响应 | 成功标记 → 错误文案 → 登录 Cookie → 验证码 → 跳转 → 限流 → `info_page` → `unknown`（见第 3 节） |

`regFrame.do` 的查询参数（`_form_url()` 按此构造 GET；POST 的隐藏域以服务端返回
为准）：

```text
regMode=reg_normal
postLoginHandler=refreshParent
displayMode=            bizId=          redirectUrl=      css=
appId=u4399             gameId=         noEmail=false     regIdcard=true
autoLogin=false         cid=            aid=              ref=
level=4                 mainDivId=popup_reg_div
includeFcmInfo=false    externalLogin=qq
fcmFakeValidate=false   expandFcmInput=false
userNameLabel=          userNameTip=    welcomeTip=
v=<毫秒时间戳>
```

> 本库默认 `app_id="u4399"`、`level=4`，可用参数覆盖。
> 这些只是**拉表单**的 query 参数；真正提交哪些字段由 2.2/2.3 决定。
> 不同入口（如 `my.4399.com`、移动端 `www_home`）可能使用不同 appId/level；
> 本项目只记录了 `u4399` 的默认值，其他组合未验证提交效果。

> **请求头**：本库的 POST 表单使用 `application/x-www-form-urlencoded`；unified 的
> POST 用 `Referer` = regFrame 自身，并带 `Origin: https://ptlogin.4399.com` 与
> `Sec-Fetch-*`。web 路径的 Referer 为 `https://web.4399.com/user/reg.php`。
>
> **关于 `202` + 「请稍后再试~」**：历史上观察到它可能是**间歇性**限流；
> 本库统一归类为 `kind="throttled"`（见第 3/4 节），不会把它当成成功。

会话要点：真正把 GET 与 POST 串起来的是 Cookie（`USESSIONID`）。表单里的
`sessionId` 通常为空，实际会话靠 Cookie 识别。因此 `submit_registration()` 在
同一个 `RemoteSession`（带 `CookieJar`）内先 GET 再 POST。

### 2.2 实际提交字段

`_build_payload()` 以过滤后的 hidden 为基线，写入/覆盖下列字段。按历史抓包中
`regFrame.do` 下发 15 个未剔除 hidden 的情况，字段数为 **23 个**（默认含实名）；
`UNIFIED_SEND_REALNAME=False` 时为 **21 个**。实际数量会随服务端返回的 hidden
集合变化。

**本库显式写入（历史字段集下 8 个；若服务端 hidden 没有 `regMode`，还会补 1 个）**：

| 字段 | 本库取值 | 说明 |
|---|---|---|
| `username` | `bundle.username` | 6~20 位；服务端页面会预填一个 10 位数字候选（`id="j-username"`） |
| `password` | `bundle.password` | 6~20 位；`sec=1` 时加密 |
| `passwordveri` | 同 `password` | 确认密码；`sec=1` 时加密 |
| `appId` | 参数，默认 `u4399` | 业务方标识 |
| `level` | 参数，默认 `4` | 注册等级 |
| `realname` | `bundle.realname` | 真实姓名；`sec=1` 时加密；`UNIFIED_SEND_REALNAME=True`（默认）时写入 |
| `idcard` | `bundle.idcard` | 18 位身份证；`sec=1` 时加密；同上 |
| `sec` | 服务端表单值；缺失按 `1` | `1` = 密码与实名字段 AES 加密；其它 = 明文 |

另外 `_build_payload()` 会确保 `regMode` 存在：若服务端 hidden 没有提供，则补
`reg_normal`。

**原样回传的 hidden 域（历史抓包中为 15 个）**：

`regMode`、`sessionId`、`postLoginHandler`、`displayMode`、`bizId`、`gameId`、`cid`、
`externalLogin`、`aid`、`ref`、`css`、`redirectUrl`、`regIdcard`、`noEmail`、
`crossDomainIFrame`。

> 这些值不猜测，按服务端 `regFrame.do` 返回原样回传；只有 `regMode` 缺失时补
> `reg_normal`。`sessionId` 通常为空，会话靠 `USESSIONID` Cookie。
> 历史列表仅供对照，实际以 `parse_registration_form()` 拿到的 `form.hidden` 为准。

### 2.3 被剔除的 13 个字段（`UNIFIED_DROP_FIELDS`）

项目历史记录显示：把下面这些隐藏域**原样回传**时，`POST register.do` 可能返回
空白「4399提示」页（`info_page` 壳：无 `<div id="Msg">`、无登录 Cookie，注册不发生）。
按 `UNIFIED_DROP_FIELDS` 剔除后，同一套数据在当时可以建号；根因记录为这些字段，
而不是风控封 IP。当前代码无条件剔除这 13 个字段。

| 类别 | 字段 | 说明 |
|---|---|---|
| 布局 / 防沉迷 / 前端开关（9 个） | `crossDomainUrl`、`mainDivId`、`showRegInfo`、`includeFcmInfo`、`expandFcmInput`、`fcmFakeValidate`、`realnameValidate`、`userNameLabel`、`iframeId` | 弹窗容器/跨域 iframe/是否展示注册信息/前端校验开关；服务端有默认值，不需要回传 |
| 协议 / 联系字段（4 个） | `email`、`reg_eula_agree`、`autoLogin`、`fCaptcha` | 历史记录中与实名一起回传会导致空白提示页；无论实名开关如何都应剔除 |

- 常量：`from gen4399.submit import UNIFIED_DROP_FIELDS`（`frozenset`，13 个）。
- 注意：`crossDomainUrl` 被剔除，但 `crossDomainIFrame` **保留**（历史 15 个
  hidden 之一）。
- `realname`/`idcard` **不在** `UNIFIED_DROP_FIELDS` 中：它们由
  `UNIFIED_SEND_REALNAME` 控制是否写入，默认写入并加密，详见 2.5。
- 常量列表在 `gen4399/submit/__init__.py`；`gen4399.constants` 也再导出。

### 2.4 AES 加密（`sec=1`）

4399 前端 `validation.js` 的加密函数（CryptoJS 口令模式）：

```js
function encryptAES(IdVal) {
    return CryptoJS.AES.encrypt(IdVal, 'lzYW5qaXVqa').toString();
}
```

实现语义：

```
口令 lzYW5qaXVqa（公开硬编码，不是秘密）
        │
EVP_BytesToKey(MD5, 随机 8 字节 salt)   # D_i = MD5(D_{i-1} + passphrase + salt)
        │  → 32 字节 key + 16 字节 IV
AES-256-CBC + PKCS#7 填充
        │
Base64("Salted__" + salt + ciphertext)  # 密文以 U2FsdGVkX1 开头
```

- 默认加密 4 个字段：`password`、`passwordveri`、`realname`、`idcard`
  （`ENCRYPTED_FIELDS` 的顺序为 `("password", "passwordveri", "realname", "idcard")`；
  `_build_payload()` 按字段是否存在于 payload 决定实际加密列表）。
- 关掉 `UNIFIED_SEND_REALNAME` 时不发实名，只剩 2 个加密字段。
- `sec` 缺失时按 `"1"` 处理；`sec` 为其它值时不做 AES 加密（按服务端协议明文提交）。
- 每次加密使用**新的随机 salt**，同一明文两次密文不同。
- 已知互操作样本：`U2FsdGVkX1+XT5RHET9nj1g596L2dfzHBYuZLXYyWJI=`
  解密为明文 `123456`（`decrypt_aes()` 可验证）。
- 本库实现：`gen4399/_aes.py`，**纯标准库**（自实现 AES-256 + `hashlib.md5`），
  不新增运行时依赖；`encrypt_aes()` 用于提交，`decrypt_aes()` 仅用于互操作验证。
- 这不是安全存储/保密方案：口令公开、实现只用于构造符合协议的表单字段。

### 2.5 `UNIFIED_SEND_REALNAME`（默认 `True`）

| 取值 | POST body | `encrypted_fields` |
|---|---|---|
| `True`（默认） | 含 `realname`/`idcard`（AES 加密） | `("password", "passwordveri", "realname", "idcard")` |
| `False` | 不含 `realname`/`idcard` | `("password", "passwordveri")` |

- 常量：`from gen4399.submit import UNIFIED_SEND_REALNAME`（模块级 `bool`，默认
  `True`）。运行期修改请用
  `from gen4399 import configure; configure(unified_send_realname=False)`
  或直接改 `gen4399.submit.UNIFIED_SEND_REALNAME = False`；
  给 `from ... import` 进来的局部名字重新赋值不会影响模块里的值。
- `configure()` 返回 `{"unified_send_realname": bool}`，`current_config()` 读取当前值。
- 注意：`reg_eula_agree` / `autoLogin` / `fCaptcha` 无论实名开关如何都**必须剔除**；
  它们与实名一起回传时，历史记录显示会返回空白提示页。
- 请只使用**本人**、未绑定过 4399 的真实身份；使用他人身份可能违法，也违反
  用户协议。

### 2.6 图形验证码（unified）

服务端在风控判定下会重新渲染一个带图形验证码的表单，常见特征：

- 页面带 `inputCaptcha`（可见输入框）或 `fCaptcha`（模板里的输入框）；
- 页面带 `captcha.do?captchaId=…`。

处理流程（`submit_unified()`）：

1. 原 payload 首次 POST；
2. 结果不成功、传了 `captcha` 回调、还有轮数时，从响应 body 提取 `captchaId`；
   没有 `captchaId` 则停止；
3. `GET https://ptlogin.4399.com/ptlogin/captcha.do?captchaId=<id>` 取图；
4. 调 `captcha(image)`；空串则跳过本次并进入下一轮（消耗一轮）；
5. 重提交 payload：
   - 以响应页表单的新 hidden 为基线（同样按 `UNIFIED_DROP_FIELDS` 过滤）；
   - 显式回填 `username`、`password`、`passwordveri`；
   - 写入验证码字段：页面有 `name="inputCaptcha"` 就用 `inputCaptcha`，否则
     用 `fCaptcha`（服务端校验的是 `inputCaptcha`，只发 `fCaptcha` 会得到验证码错误）；
   - 若响应页 hidden 提供 `sessionId`，使用其值（服务端据此对应本次验证码）；
6. 重新分类，直到成功或轮数用尽；成功后 message 形如
   「注册成功（第 N 轮图形验证码后通过；…）」。

> **实现细节**：`_captcha_retry_payload()` 只显式回填
> `username`/`password`/`passwordveri`；若响应页的 hidden 里没有回显
> `realname`/`idcard`，重试提交的实名字段以页面 hidden 为准（可能为空）。
> 这是当前实现的边界，遇到统一的验证码重试时请用小范围实测确认（或核对响应页
> hidden 是否回显实名）。

- 没有 `captcha` 回调但响应里能提取到 `captchaId` 时，最终 `kind="captcha"`。
- 回调存在但轮数用尽，仍为 `captcha`，message 会给出轮次和最后提示。
- `captcha_attempts` 默认 3；每轮都重新取图。
- `matcher_captcha_solver()` 专解 unified 的 60×30 验证码；需要本机 ImageMagick。

### 2.7 历史样本（2026-11-08，已脱敏）

成功页的历史特征如下，**仅作对照**，当前分类只按第 3 节的规则：

```text
POST https://ptlogin.4399.com/ptlogin/register.do
→ 200 text/html
  脚本：msnger.emit("isAutoRegSuccess",true)
  可见文本：注册成功 请一定记住您注册的用户名和密码！用户名：… 密码：…
  Set-Cookie: Pauth=…; Uauth=…; Xauth=…; Puser=…; Pnick=…; Qnick=…;
              ck_accname=…; ptusertype=…（等）
```

- 成功页曾回显明文密码；本库 `_redact_text()` 在解析前把密码/身份证/姓名替换成
  `***`，因此 `SubmitResult.message` 与 `to_dict()` 不含明文密码。
- 失败页历史结构：HTTP 200 重渲染 HTML，错误在
  `<div id="Msg" class="login_hor login_err_tip">…</div>`，同页含
  `isAutoRegSuccess=false`（例如空用户名 → 「用户名格式错误」）。
- 空白「4399提示」页历史结构：`<body id="info_page">` 外壳、无 `#Msg`、无登录
  Cookie；当前分类为 `unknown` 并带专用提示。

---

## 3. 结果判定

### 3.1 unified（`_classify_response()`）

判定顺序（成功标记先于错误文案，避免把带「注册成功」文案的成功页误判为失败）：

| 顺序 | 条件 | `kind` | `ok` |
|---|---|---|---|
| 1 | `isAutoRegSuccess` 赋值/逗号/冒号后接 `true`（不含 `== true` 比较式） | `success` | `True` |
| 2 | `<div id="Msg">` 有非空文案 | `rejected` | `False` |
| 3 | 提交后新增登录 Cookie（名字见 `_LOGIN_COOKIE_NAMES`） | `success` | `True` |
| 4 | 页面含「验证码」或 `captcha` | `captcha` | `False` |
| 5 | 最终 URL 跳离 `ptlogin.4399.com`（且 2xx/3xx） | `success` | `True` |
| 6 | 页面命中限流文案 | `throttled` | `False` |
| 7 | 页面是 `info_page` 空白「4399提示」壳 | `unknown` | `False`（专用提示） |
| 8 | 其它 | `unknown` | `False` |

`_LOGIN_COOKIE_NAMES`：`Pauth`、`Pauths`、`Uauth`、`Xauth`、`Puser`、`Pnick`、
`Qnick`、`user_4399`、`ck_accname`、`ptusertype`（只看名字，不看值）。

### 3.2 web（`_classify_web_response()`）

见 1.4。补充：

- `state=true` 的 message 在 `validateState` 不属于 `None`/`""`/`2`/`"2"` 时会附加
  「可能需要激活或补充信息」提示。
- `msg` 命中限流文案归类为 `throttled`，再落回 `rejected`。
- 非 JSONP 响应在 `_web_step()` 中单独记为 `unknown`，并附页面摘要。

### 3.3 结果与脱敏

- `SubmitResult.login_cookies` 记录提交后 CookieJar 中的登录 Cookie 名字（不含值）；
  `field_names` 记录提交字段名（不含值）；服务端文案中的已知密码/身份证/姓名
  会被替换成 `***`。
- `final_url` 会去掉 query/fragment；`proxy` 中的账号密码会打码。
- `unknown` 不代表失败：请登录 `https://u.4399.com/` 确认；**不要**立即重跑
  提交（可能已建号，重跑要么被拒要么造成重复注册）。

---

## 4. 安全与合规

- **准备与提交分离，调用即提交**：库不会自行提交；`prepare_registration()` 只准备
  数据。显式调用 `submit_registration()`，或运行 `gen4399 submit` / `gen4399 batch` /
  `scripts/make_account.py`，都会直接发送注册请求；调用前请确认身份与协议。
- **提交会联网**：`web` 依次 GET `reg.php`、用户名校验、`checkUser`（取
  `encryptCode`），再 GET `user/?_c=reg&jsoncallback=<cb>&<query>`；`unified` 先
  GET `regFrame.do`，随后 POST `register.do`。需要用户名查重时还会调用 `isExist.do`。
  完全离线环境无法完成提交（`--offline` 只能跳过 prepare 阶段的查重）。
- **图形验证码**：`captcha` 回调由调用方提供，或使用库内置的模板识别器 /
  自学习字库 / 人工 / 外部命令组合。库内置识别器按 4399 的 60×30 模板或 web
  的 150×45 字库识别图片；协议上的「取图 → 识别 → verifyCode/重提交」是 4399
  正常的注册流程，不是绕过风控。遇到服务端未提供验证码入口或未知风控页时，
  本库不会尝试绕过。
- **识别回调的输入是图片原始字节**：`HttpResponse.raw`；`is_binary` 可判断
  `Content-Type` 是否非文本。回调拿到的是图片字节，可自行保存或送入 OCR。
- **`--captcha-cmd` 会用 `shell=True` 执行外部命令**：命令串由使用者提供，不要
  拼接不可信输入；超时/非 0 退出抛 `CaptchaSolverError`（CLI 退出码 2）。
  `--captcha-prompt` / `--captcha-dir` 会把验证码图片写到磁盘（0600），注意清理。
- **实名绑定限制**：项目早期记录中，已用于实名绑定的身份证再次注册被服务端拒绝，
  返回 `msg="姓名身份证不匹配"`（`kind="rejected"`），与「姓名与身份证不一致」的
  文案相同，仅凭响应无法区分。请只使用**本人**、未绑定过 4399 的真实身份信息；
  使用他人身份证号可能违法，也违反 4399 用户协议。
- **PII 流向**：只发往 4399 官方端点（`ptlogin.4399.com` / `web.4399.com`），
  不经过任何第三方服务器（除非你显式配置了代理）。`unified` 的 AES 与 `web` 的
  DES 都是公开算法/口令，**不提供机密性保护**。`unified` 默认发送
  `realname`/`idcard`（与密码一起 AES 加密）；`web` 的 `true_name`/`sfz`（以及
  `login_name`/`qq`）是明文（GET query，URL/代理日志可见）。
- **代理会改变 PII 的信任边界**：配置 `--proxy` / `--proxy-file` 后，请求会经过
  第三方代理；由于加密口令/算法公开，代理运营者等同于能看到明文姓名/身份证/
  密码。只在完全信任的代理上使用，或干脆直连。
- **注册请求不自动重试**：web 的注册 GET 用 `RemoteSession.get_once()`、unified 的
  注册 POST 也只尝试一次；超时 / 5xx / 429 均直接抛错，防止重复提交。普通只读 GET
  （reg.php、用户名校验、encryptCode、验证码图、verifyCode、unified 的 regFrame）
  仍按 GET 重试策略执行。`throttled` 是唯一例外：服务端明确表示限流、不会建号，
  `submit_registration` 默认整体退避重试 1 次（`throttle_retries=1`，首次等
  `throttle_backoff=20` 秒，之后翻倍；传 0 关闭）。图形验证码的「重提交」只在
  `verifyCode` 通过后发生（web，且会重新取 `encryptCode`、重新加密），或按
  `captchaId` 页面流程发生（unified），最多 `captcha_attempts` 轮。
- **遵守 ToS**：4399 用户协议/用户守则禁止未经许可的自动化注册与批量操作；
  是否允许脚本提交请自行确认。
- **脱敏**：结果对象与日志不含明文密码、身份证或 Cookie 值；
  `SubmitResult.to_dict()` 可安全落盘。`unified` 成功页会回显明文密码，
  本库在解析前用 `_redact_text()` 把密码/身份证/姓名替换成 `***`；`web` 服务端
  文案若回显 PII 也同样替换。
- **注意**：`RegistrationBundle` 的默认打码（`masked_fields()` / `as_text()` /
  `to_dict(include_secrets=False)`）会遮身份证、密码、姓名与 QQ，`username` 仍是
  明文；`--account` 与 `scripts/make_account.py` 会输出明文密码。详见
  [SECURITY.md](../SECURITY.md)。

## 5. 限制、历史状态与未验证项

| 项 | 说明 |
|---|---|
| 历史建号结果 | 2026-11-08 的记录中 web/unified 两条路径都曾成功；只代表当次 HTTP 响应/账号创建，不是当前保证 |
| 历史 `web` 图形验证码流程 | 记录中走通过 `code=200 → 取图 → 识别 → verifyCode → chk_code`；当前代码还会在 verifyCode 通过后重新取 `encryptCode`、重新加密再提交 |
| `web` 用户名校验失败 | 返回 `kind="rejected"`、`endpoint` 是用户名校验接口、`field_names` / `encrypted_fields` 为空，不发送注册 GET |
| 历史实名绑定拒绝 | 记录中返回 `msg="姓名身份证不匹配"`，无法区分已绑定与实名不通过 |
| 历史 unified 空白提示页 | 记录为 13 个隐藏域导致，按 `UNIFIED_DROP_FIELDS` 剔除后正常；当前代码无条件剔除 |
| 字段数 | 历史抓包下默认 23 个、关实名 21 个；实际以服务端 `regFrame.do` 返回的 hidden 集合为准 |
| `web` 手机验证码（`code=360`） | 本库归为 `captcha`，不做自动处理 |
| `web` 的 `validateState` 语义 | 非 `2` 时仅作提示；其余语义未验证 |
| unified 图形验证码重试 | 代码按 `captchaId` 页面流程实现；重试 payload 的实名字段以响应页 hidden 为准（见 2.6） |
| 浏览器 JSONP GET vs 本库 GET | 当前实现与浏览器一致：字段全部在 query，`jsoncallback` 由本库生成；注册 GET 用 `get_once()`，不自动重试 |
| `appId` / `level` 其他取值 | 只验证了拉表单；未逐一验证提交效果 |
| 实名/身份证服务端核验细节 | 未纳入本库 |
| 验证码图片样式/有效期、风控升级、频率限制 | 以服务端实际下发为准；限流被识别为 `throttled` |
| ToS/协议文本 | 以 `getUserAgreements.do` 实际下发为准 |

> 任何字段/端点/风控变化都可能导致提交失败；提交后用
> `SubmitResult.endpoint` / `field_names` / `encrypted_fields` 核对实际请求
> （提交前可对照源码与 `form build` 检查字段与加密开关）。

## 6. 代码位置与用法

| 文件 | 内容 |
|---|---|
| `gen4399/submit/__init__.py` | `submit_registration()`、提交常量（`ENCRYPTED_FIELDS`、`UNIFIED_DROP_FIELDS`、`UNIFIED_SEND_REALNAME`、web 端点含 `WEB_REG_PAGE_URL` / `WEB_VALIDATE_USER_API`）、`_build_payload()`、限流退避 |
| `gen4399/submit/web.py` | web 路径：GET 注册页、GET 用户名校验、`checkUser` 取 key、DES 加密、GET JSONP 判定、验证码校验后重新取 key/重新加密再 GET 重提交、`verify_account()` 调用 |
| `gen4399/submit/unified.py` | unified 路径：拉表单、AES、验证码重提交、响应分类 |
| `gen4399/submit/_common.py` | 账号复核、登录 Cookie 名单、JSONP 回调、参数校验、验证码反馈 |
| `gen4399/_submit_types.py` | `SubmitResult`、`SubmitError`、结果工厂、脱敏/文本工具、`mask_proxy()` |
| `gen4399/_submit_classify.py` | `_classify_response()`、`_classify_web_response()`、JSONP 解析 |
| `gen4399/_captcha.py` | `CaptchaSolver`、`CaptchaSolverError`、人工/外部命令/自动/模板识别器、`make_solver()` |
| `gen4399/_captcha_matcher.py` | 60×30 模板匹配（25 个模板，需 ImageMagick 解码） |
| `gen4399/_captcha_templates.py` | 60×30 模板数据（vendored，MIT） |
| `gen4399/captcha_web.py` | web 150×45 自学习识别器、`WebCaptchaBank`、`segment_glyphs()`、`benchmark()` |
| `gen4399/captcha.py` | 验证码回调公开命名空间 |
| `gen4399/_web_captcha_seed.json` | web 字库种子：29 个字符 / 414 个字形 |
| `gen4399/_aes.py` | `encrypt_aes()` / `decrypt_aes()`（CryptoJS 兼容 AES-256-CBC） |
| `gen4399/_des.py` | `encode_4399()`（DES/3DES-ECB） |
| `gen4399/remote/_http.py` | `RemoteSession`（CookieJar；普通 GET 按策略重试、`get_once()` 单次注册 GET、POST 单次）、`parse_registration_form()`、`HttpResponse`、`RegFormSnapshot` |
| `gen4399/cli.py` | `submit` 子命令、legacy `--submit/--app-id/--level`、验证码与传输选项 |
| `gen4399/__init__.py` | 顶层导出（`submit_registration`、`SubmitResult`、`SubmitError`、`CaptchaSolver`、`CaptchaSolverError` 等）；常量仍从 `gen4399.submit` 取 |
| `gen4399/constants.py` | 规则/端点/字段策略常量再导出 |
| `scripts/make_account.py` | 读身份 → `prepare_registration()` → `submit_registration()` → 保存 `accounts.json`（调用即提交） |

### Python API

```python
from gen4399 import (
    RegistrationProfile, prepare_registration,
    submit_registration, SubmitResult, SubmitError,
    prompt_captcha_solver,      # 人工输入
    command_captcha_solver,     # 外部 OCR 命令
    matcher_captcha_solver,     # unified 60×30 内置识别器
    CaptchaSolverError,
)
from gen4399.captcha import learning_captcha_solver   # web 150×45 自学习字库

profile = RegistrationProfile("张三", "460206194611192084", qq="123456789")

# web 路径（调用 submit_registration() 即真实提交）
web = prepare_registration(profile, path="web")
solver = learning_captcha_solver()               # web 验证码；或 prompt_captcha_solver()
r = submit_registration(
    web,
    captcha=solver,
    captcha_attempts=3,
)
print(r.kind, r.ok, r.captcha_attempts, r.message)
print(r.endpoint, r.encrypted_fields)            # web：('login_password','relogin_pwd')

# unified 路径（调用即真实提交；默认连实名一起提交，realname/idcard 也 AES 加密）
uni = prepare_registration(profile, path="unified")
r = submit_registration(uni, captcha=matcher_captcha_solver())
print(r.kind, r.endpoint, r.encrypted_fields)    # unified 默认 4 个 AES 字段
print(len(r.field_names))                        # 历史字段集下为 23

# 只想建「不实名」账号时：
# from gen4399 import configure
# configure(unified_send_realname=False)          # → 历史字段集下 21 字段 / 2 个加密字段
```

### CLI

```bash
# web 路径（调用即真实提交）
gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084

# web 路径 + 图形验证码
gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084 \
    --captcha-learn --captcha-dir ./captcha
gen4399 submit --form-path web --realname 张三 --idcard 460206194611192084 \
    --captcha-cmd "tesseract stdin stdout -l eng --psm 8" --captcha-attempts 5

# unified 路径（子命令默认；验证码用 60×30 内置识别器）
gen4399 submit --realname 张三 --idcard 460206194611192084
gen4399 submit --realname 张三 --idcard 460206194611192084 --captcha-matcher

# 便捷脚本同样支持（调用即提交）
python scripts/make_account.py --form-path web --captcha-learn
```

### 批量提交与相关 CLI 的当前行为

- `gen4399 batch` 默认 `--form-path unified`；调用即提交（每个身份都会发送注册
  请求；web 用 GET，unified 用 POST）。
- 账号落盘/断点续跑：CLI 用 `--output-file FILE` 传给 `run_batch(output=...)`，
  也可用 Python API `run_batch(..., output="accounts.json")`；`--output DIR` 另写
  汇总 `batch.json`（0600）。
- `batch --offline` 会传给 `run_batch(verify_username=False)`，跳过 prepare 阶段
  的用户名查重。
- `login` 与 `batch` 的 `--output DIR` 分别写 `login.json` / `batch.json`；
  `accounts check` 与 `captcha fetch` 会读取 `--timeout/--retries`（`accounts check`
  仍用 `--delay`、`captcha fetch` 仍用 `--interval` 控制节奏）。
- `--min-interval` 只在 `prepare` / `submit` / `account` 以及生成用户名且带
  `--verify` 的 `generate` 中 sleep；`batch` 使用 `--interval/--jitter`。

退出码：`0` 成功；`1` 被拒 / 未知 / 需要验证码（含验证码轮次用尽）/
限流；`2` 参数、网络或配置错误（含验证码命令失败）。
