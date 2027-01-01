# Security / 隐私说明

## 报告问题

如果你发现安全问题（尤其是 PII 泄露、远程请求处理问题），请通过仓库 issue
（或私下联系维护者）报告，不要公开贴出真实身份证号/账号密码/验证码答案。

## 本库的边界

- **准备与提交分离**：库不会自行提交；`prepare_registration()` 只准备数据。
  显式调用 `submit_registration()`，或运行 `gen4399 submit` / `gen4399 batch` /
  `scripts/make_account.py`，都会直接发送注册请求；调用前请确认身份与协议。
- **支持 `web` / `unified` 两条路径**：`unified` 提交 `POST /ptlogin/register.do`，
  `web` 提交 `GET /user/?_c=reg`（web.4399.com，JSONP，字段走 query）。两者都需
  显式调用或运行对应命令。
- **图形验证码**：两条路径都按协议流程处理；库内置 60×30 模板识别器
  （`matcher_captcha_solver()`）与 web 150×45 自学习字库
  （`learning_captcha_solver()`），另外提供人工输入、外部命令、OCR 自动回退等
  回调组合。识别失败时如实返回 `kind="captcha"`；不绕过风控。
- **`unified` 默认提交实名信息**：`UNIFIED_SEND_REALNAME=True`，
  `realname`/`idcard` 与 `password`/`passwordveri` 一起 AES-256-CBC 加密。
  可用 `configure(unified_send_realname=False)` 或模块属性关闭。
- **代理会改变 PII 的信任边界**：`--proxy` / `--proxy-file` 会把请求转给第三方代理。
  4399 的 AES 口令 `lzYW5qaXVqa` 公开在前端 JS 里，**加密不构成机密性保护**——
  代理运营者等同于能看到明文姓名/身份证/密码。只在完全信任的代理上使用，
  或干脆直连。
- **只应使用本人的真实身份信息**：使用他人身份证号可能违法，也可能违反 4399 用户协议。
- 身份信息默认只在内存中使用；只有显式调用 `load_profiles` / 传 `--profile-file`
  才会读取文件。只有显式真实提交时，字段才会发往 4399 官方端点，不经过任何第三方
  服务器（除非配置了代理）。
- 真实提交会联网：`unified` 先 GET 注册表单页，`web` 先 GET 注册页、校验用户名并
  取 `encryptCode`，随后发送注册请求（`web` 为 GET，`unified` 为 POST）。
  `prepare_registration()` 默认也会联网查重（`verify_username=True`），
  可用 `verify_username=False` 或 `--offline` 跳过查重；完全离线环境无法完成提交。
- 日志与错误信息**尽量**脱敏，但存在明确边界，见下一节。

## 脱敏现状与已知缺口

**已做到**：

- `Account` / `RegistrationBundle` / `SubmitResult` / `LoginResult` 的 `repr`
  遮蔽密码、身份证、Cookie 值等；
- `SubmitResult.to_dict()` 不含密码、身份证或 Cookie 值，只含字段名、Cookie 名、
  脱敏后的 `message`/端点/状态等；`final_url` 去掉 query/fragment；`proxy` 打码；
- `LoginResult.cookies` 只含名字，`to_dict()` 同样；
- 服务端文案里回显的密码/身份证/姓名会先被 `_redact_text()` 替换为 `***`；
- `prepare` / `form build` 默认遮身份证、密码、QQ/email；`--show-pii` 才显明文
  （会打印警告）；
- `--output`、`bundle.save()`、`account.save()`、`append_account()`、
  `_write_private()`、验证码图片、`--diagnose` 响应文件均使用 0600；
- 身份文件权限过宽（POSIX 下 group/other 有权限）会发 `UserWarning`；
- 远程日志只记录去掉 query 的 URL；`--min-interval` / `--interval` / `--delay`
  等节奏选项可降低频率（各命令支持的参数不同）；
- `--captcha-dir` / 人工识别的图片、字库文件均按 0600 写入；
- `.gitignore` 已忽略 `sfz.txt`、`accounts.json`、`registration-response-*.html`。

**源码核对的缺口（写日志/贴图前请自行处理）**：

- `RegistrationBundle.masked_fields()` / `as_text()` / `to_dict(False)` / `repr()`
  与 `--build-form` 默认遮身份证、密码、姓名、QQ（`true_name` / `realname`）；
  `username` 仍为明文；`RegistrationBundle.to_dict()` 默认
  `include_secrets=True`；
- `profile check --json` 输出明文 `realname`/`qq`（身份证是打码的）；
- `--account` 默认把密码输出到 stdout；`--json` 与 `--output` 也含明文密码；
  `Account.to_dict()` 没有打码选项；
- `scripts/make_account.py` 在成功/unknown 时会打印明文密码，`--json` 含
  `password`，并写入 `accounts.json`（0600，含明文）；
- `parse_profile_line()` 的格式错误消息可能带原始行文本（可能含身份证号）；
  身份文件读取失败时请勿把原始报错直接贴到公开渠道；
- `--diagnose` 会把脱敏后的响应可见文本打印到 stderr、并保存脱敏 HTML（0600）；
  仍请在分享前检查；
- `RegistrationBundle.save()` / `Account.save()` 等是「先创建文件 → 再 chmod 0600」，
  存在短暂权限窗口；`append_account()` 使用临时文件 + `os.replace`，创建时已指定
  0600；
- `--show-pii` / `--output --show-pii` 会输出明文身份证/密码/QQ；
- `--captcha-prompt` 会把验证码图片写到临时目录或指定目录，注意清理。

> `unified` 成功页历史上会回显明文密码；本库在解析前就替换为 `***`，不会进入
> `message` / `to_dict()` / JSON 输出。`web` 服务端文案若回显 PII 也同样替换。

## 提交能力：风险与同意要求

使用 `submit_registration()` 或 `gen4399 submit` / `gen4399 batch` /
`scripts/make_account.py` 前，请确认：

1. **你提交的是本人的真实身份信息**；使用他人身份证号可能违法，也违反 4399 用户协议。
2. **你已阅读并同意 4399 用户协议/隐私政策**。4399 用户协议与用户守则禁止未经许可的
   自动化注册与批量操作；是否允许脚本提交请自行确认。
3. **不要批量注册**：不要用本库为他人或批量创建账号。CLI 检测到多身份时会在 stderr
   警告，但那只是提醒，不构成任何授权；`batch` 与 `--profile-file` 都不会代替你确认
   授权。
4. **PII 流向**：真实提交只把字段发往 4399 官方端点（`ptlogin.4399.com` /
   `web.4399.com`）。`unified` 的 AES 口令 `lzYW5qaXVqa` 与 `web` 的 DES 算法/
   `encryptCode` 都公开在前端 JS 中，**都不构成机密性保护**，只是协议要求；
   `web` 的 `true_name`/`sfz` 更是明文，且现在随注册 GET 放在 URL query 中
   （可能进入代理/访问日志）。`unified` 把姓名/身份证也与密码一起 AES 加密
   （4 个字段）；更在意 PII 时优先用 `unified`。
5. **提交前先核对**：库不会自动提交，`prepare_registration()` / `gen4399 prepare` /
   `form build` 只准备、不发送注册请求。提交前先核对端点、字段与加密开关
   （`unified` 看 `sec`，`web` 看 `encryptCode`/DES 字段），调用即发送注册请求。
6. **注册请求不自动重试**：`web` 注册 GET 用 `RemoteSession.get_once()` 单次发送，
   `unified` 注册 POST 也只尝试一次。超时后服务端可能已建号；请先尝试登录确认，
   不要立即重跑。唯一例外是 `kind="throttled"`（服务端明确限流、不会建号），此时
   `submit_registration` 默认整体退避重试 1 次；可传 `throttle_retries=0` 关闭。
7. **成功判定仍可能出错**：两条路径的判定都是启发式的；项目历史记录（2026-11-08）
   中两条路径都曾建号成功，但那只是当时的历史记录，不是当前保证。请以登录
   `https://u.4399.com/` 为准；`unknown` 不代表失败。
8. **不绕过风控**：验证码回调由调用方提供，或使用库内置识别器 / 自学习字库 /
   人工 / 外部命令组合；识别不出时返回 `kind="captcha"`。历史记录中已用于实名绑定
   的身份证再次注册会被 4399 拒绝（`msg="姓名身份证不匹配"`），但该文案无法区分
   「已绑定」与「实名不通过」，不要据此断言「一证一号」；请只使用本人未绑定过
   4399 的身份证。
9. **`--captcha-cmd` 会经 shell 执行命令**：命令串由你提供，不要拼接不可信输入；
   外部命令失败会抛 `CaptchaSolverError` / CLI 退出码 2。
10. **提交前后保存好密码**：`gen4399 submit` 默认只在成功时打印用户名，加
    `--show-pii` 才会打印密码；`scripts/make_account.py` 会打印并写入
    `accounts.json`（含明文，0600）。注册成功后请立即保存账号信息。

## 建议

- 身份文件请 `chmod 600`（库会对过宽权限给出警告）。
- 不要将 `--show-pii` 的输出、`accounts.json` 的明文密码或 `--diagnose` 的原始
  响应贴到聊天/issue/日志。
- 远程接口有频率限制，请遵守各命令的节奏参数（`--min-interval` / `--interval` /
  `--delay`）与重试策略，避免批量骚扰。
- 使用 `--proxy` 前先评估代理运营者的可信度；不要在不信任的代理上提交真实身份信息。
- 运行验证码识别前确认本机 ImageMagick / OCR 命令的来源可信；`--captcha-cmd`
  不要拼接不可信输入。
- 使用 `batch` 时遵守 `--interval` / `--jitter` 与 `--max-failures`，不要连续重试。
- 文档/测试中的身份证号是合成测试夹具，不要用于真实注册。
- 升级到新版本后先读 `CHANGELOG.md` 与 `README.md` 的安全说明，并用
  `prepare` / `form build` 与源码核对字段与端点是否变化。
