# 4399 注册规则快照与维护

本库的规则来自 4399 前端 `validation.js` 与注册页提示，**不是官方文档**。
4399 可能随时改规则；这里记录快照与复核流程。当前实现以源码为准：
规则常量在 `gen4399/core.py` / `gen4399/identity.py`，表单在 `gen4399/forms.py`，
规则元信息在 `gen4399/_rules.py`。

## 当前快照

| 项 | 值 |
|---|---|
| `RULES_VERSION` | `4399-2026-11` |
| `RULES_CHECKED_AT` | `2026-11-07` |
| `RULES_SOURCES` | `https://web.4399.com/user/reg.php`、`https://u.4399.com/register.html`、`https://ptlogin.4399.com/ptlogin/regFrame.do` |
| 密码长度 | 6~20 |
| 用户名长度 | 6~20 |
| 生成默认长度 | 密码 16、用户名 12 |
| 生成字符集 | 密码 62（大小写字母 + 数字）；用户名 36（小写字母 + 数字） |

## 规则摘要

- 密码：6~20 位，仅 ASCII 字母数字；不能纯数字 / 纯小写 / 纯大写；区分大小写。
- 用户名：6~20 位，仅 ASCII 字母数字；允许纯数字（4399 自动分配的账号就是
  10 位纯数字）。
- 真实姓名：2~30 位中文（含 `·` / `•`），或英文姓名（空格分隔）。
- 身份证：18 位，出生日期合法（1850~2050），GB 11643 校验码正确；
  4399 不接受 15 位身份证。
- QQ：选填；4~11 位数字；空串合法；校验前会 `strip()`。

实现位置：

| 规则 | 函数 |
|---|---|
| 密码校验 | `gen4399.core.validate()` / `is_valid()` |
| 用户名校验 | `gen4399.core.validate_username()` / `is_valid_username()` |
| 姓名 / 身份证 / QQ | `gen4399.identity.validate_realname()` / `validate_idcard()` / `validate_qq()` |
| 表单定义 | `gen4399.forms.WEB_USERNAME_FORM` / `UNIFIED_FORM` / `FORMS` |
| 整表校验 | `gen4399.forms.check_registration_form()` |

> 4399 前端的函数名拼写就是 `CheakPWD` / `CheakUsername`（不是 `Check...`），
> `scripts/verify_rules.py` 检查关键字时也使用原拼写。

## 复核流程

```bash
python scripts/verify_rules.py                 # 检查 RULES_SOURCES
python scripts/verify_rules.py URL ...         # 检查指定 URL
```

脚本只做 GET + 子串搜索，不提交任何数据。默认逐个 GET `RULES_SOURCES` 里的 3 个
页面，检查 `gen4399._rules.RULE_KEYWORDS` 中的关键字是否仍全部出现：

```python
RULE_KEYWORDS = ("CheakPWD", "CheakUsername", "6~20", "字母和数字")
```

每个页面最多读 2 MiB，单次超时 15 秒。退出码：**0** = 全部命中；
**1** = 有关键字缺失（规则可能变了）；**2** = 有 URL 网络错误（脚本遇到第一个
网络错误就返回，不再检查后续 URL）。传入格式非法的 URL 可能让 `urllib` 抛出
未捕获的 `ValueError`，此时不会得到规范的退出码。

> 只有 GET + 关键词搜索，不提交任何数据。这个脚本只是关键词冒烟，不是结构校验；
> 页面改版但关键字仍在时它不会报警。

## 规则变化时怎么改

1. 打开注册页 / `validation.js`，确认新规则；
2. 更新 `gen4399/core.py`（密码/用户名常量与 `validate*`）；
3. 更新 `gen4399/identity.py`（姓名/身份证/QQ 校验）；
4. 更新 `gen4399/forms.py`（字段定义与整表校验）；
5. 更新 `gen4399/_rules.py` 的 `RULES_VERSION` / `RULES_CHECKED_AT` /
   `RULES_SOURCES` / `RULE_KEYWORDS`（如来源或关键字变化）；
6. 补测试并更新本文件、`README.md` 与 `CHANGELOG.md`；
7. 跑 `python scripts/verify_rules.py`、测试与 doctest。

## 提交协议摘要（详见 [submit.md](submit.md)）

> 2026-11-07 / 2026-11-08 的抓包与建号记录属于**历史记录**，只代表当时的服务端
> 与当时的代码版本，不是当前版本的保证。当前实现见
> `gen4399/submit/`、`gen4399/_submit_classify.py`、`gen4399/remote/_http.py`。

### 端点

| 用途 | 端点 |
|---|---|
| unified 注册表单 / 分配账号 | `GET https://ptlogin.4399.com/ptlogin/regFrame.do` |
| unified 提交 | `POST https://ptlogin.4399.com/ptlogin/register.do`（表单 `action`，以页面为准） |
| 用户名查重 | `GET https://ptlogin.4399.com/ptlogin/isExist.do` |
| web 注册页 | `GET https://web.4399.com/user/reg.php` |
| web 用户名前置校验 | `GET https://web.4399.com/user/?_c=reg&_a=checkUser&type=user` |
| web 取密码 key | `GET https://web.4399.com/user/?_c=login&_a=checkUser` |
| web 提交 | `GET https://web.4399.com/user/?_c=reg`（JSONP，字段在 query） |
| web 图形验证码 | `GET https://web.4399.com/util/?_c=code&t=reg` |
| web 验证码校验 | `GET https://web.4399.com/user/?_c=reg&_a=verifyCode` |
| unified 图形验证码 | `GET https://ptlogin.4399.com/ptlogin/captcha.do?captchaId=…` |

### unified

```
GET regFrame.do?…                       # 下发 Cookie，返回 <form> + hidden
  → parse_registration_form()           # action / hidden / sec / 建议用户名 / has_captcha
  → 剔除 UNIFIED_DROP_FIELDS（13 个）
  → 写入 username / password / passwordveri / appId / level / sec
    （UNIFIED_SEND_REALNAME=True 时再写入 realname / idcard）
  → sec == "1" 时 AES-256-CBC 加密 password / passwordveri
    （默认再加 realname / idcard）
  → POST <form action>（通常 register.do）
  → _classify_response() 判定
```

- `UNIFIED_DROP_FIELDS`（13 个，源码可核对）：
  `crossDomainUrl`、`mainDivId`、`showRegInfo`、`includeFcmInfo`、
  `expandFcmInput`、`fcmFakeValidate`、`realnameValidate`、`userNameLabel`、
  `iframeId`、`email`、`reg_eula_agree`、`autoLogin`、`fCaptcha`。
- 历史抓包中 `regFrame.do` 的 hidden 去掉这 13 个后还剩 15 个；再加本库写入的
  6 个基础字段（`username`、`password`、`passwordveri`、`appId`、`level`、`sec`）
  = 21 个；`UNIFIED_SEND_REALNAME=True` 时加 `realname`/`idcard` = 23 个。
  实际字段数随服务端返回的 hidden 集合变化。
- `UNIFIED_SEND_REALNAME` 默认 **`True`**（`gen4399/submit/__init__.py`）。
  `sec=1` 时默认加密 4 个字段：`password`、`passwordveri`、`realname`、`idcard`；
  关闭实名后为 2 个。
- AES：CryptoJS 口令模式，`EVP_BytesToKey(MD5, 8 字节随机 salt)` →
  AES-256-CBC + PKCS#7 → `Base64("Salted__" + salt + ciphertext)`；
  口令 `lzYW5qaXVqa` 公开硬编码在 4399 前端，**不构成机密性保护**。
- 验证码：响应带 `captchaId` / `inputCaptcha` 时，取图、识别后带 `inputCaptcha`
  重提交（`sessionId` 用响应页的值）；`fCaptcha` 只是回退字段名。
- 判定顺序（`_classify_response()`）：`isAutoRegSuccess` 成功标记 →
  `<div id="Msg">` → 新增登录 Cookie → 页面含「验证码」/`captcha` →
  跳离 `ptlogin` → 限流文案 → `info_page` → `unknown`。
- 限流：`kind="throttled"`，表示没有建号；`submit_registration` 默认整体退避重试
  1 次（`throttle_retries=1`，首次 `throttle_backoff=20` 秒）。

### web

```
GET user/reg.php                         # 加载注册页（RemoteError 忽略）
  → GET user/?_c=reg&_a=checkUser&type=user&user=<username>&jsoncallback=<cb>&_=<ms>
      # 提交前用户名校验：state=true 才继续；否则 kind="rejected"
  → GET user/?_c=login&_a=checkUser&user=<username>&jsoncallback=<cb>&_=<ms>
      # JSONP {state, data}，data = encryptCode
  → encode_4399(password, encryptCode)   # DES/3DES-ECB + NUL 补齐 + "0x"+hex
  → GET user/?_c=reg&jsoncallback=<cb>&<query>
     cid=3000 / login_name / login_password / relogin_pwd / qq /
     true_name / sfz / encrypt=1
  → 解析 JSONP {state, code, msg, validateState}
  → code=200 且提供了 captcha 回调：
      GET /util/?_c=code&t=reg → 识别 → GET verifyCode
      → 重新 GET checkUser 取 encryptCode → 重新 encode_4399
      → 带 chk_code 的 GET 重提交
```

- 字段数：首次提交 8 个（不含 `chk_code`）；验证码重提交额外带 `chk_code`。
- 密码字段用 `encode_4399()`（`gen4399/_des.py`）加密；`true_name`/`sfz` 是明文
  **GET query（URL）**，可能进入日志。
- 用户名校验失败返回 `kind="rejected"`、`endpoint=WEB_VALIDATE_USER_API`，
  `field_names` / `encrypted_fields` 为空，且不会发送注册 GET。
- 注册 GET 用 `RemoteSession.get_once()` 单次发送；reg.php、用户名校验、
  encryptCode、验证码图与 verifyCode 等普通 GET 仍按 GET 策略重试。
- 判定（`_classify_web_response()`）：`state=true` → `success`；
  `code=200` → `captcha`（可重试）；`code=360` → `captcha`（手机验证码，不自动处理）；
  限流 `msg` → `throttled`；其它 `msg` → `rejected`；登录 Cookie → `success`；
  非 JSONP → `unknown`。
- 图形验证码历史记录为 150×45，web 与 unified 的字形不通用；web 自学习字库的
  种子在 `gen4399/_web_captcha_seed.json`（29 个字符 / 414 个字形）。

### 历史记录（2026-11）

- 2026-11-08 的记录中，`web` 与 `unified` 两条路径都曾真实建号成功；
  当时的账号名、密码与 Cookie 值不写入文档。
- 当时观察到 `regFrame.do` 的 13 个隐藏域原样回传会让 `register.do` 返回空白
  「4399提示」页（`info_page` 壳，无 `#Msg`、无登录 Cookie）；剔除后可建号。
  这是历史观察，当前代码仍按 `UNIFIED_DROP_FIELDS` 无条件剔除。
- 当时记录过已用于实名绑定的身份证再次注册被拒绝，`msg="姓名身份证不匹配"`；
  该文案无法区分「已绑定」与「实名不通过」。
- 判定始终是启发式的；**最终以登录 https://u.4399.com/ 为准**。
