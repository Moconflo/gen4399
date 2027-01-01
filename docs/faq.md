# 常见问题（FAQ）

**Q：为什么密码不能预校验？**
4399 没有密码校验接口，只有注册提交时才校验；本库只能保证通过公开规则
（`validate()` 在本地保证）。

**Q：`fetch` 为什么经常返回空 / 报频率限制？**
`regFrame.do` 会限流。可以调大 `--retry-delay` / `retry_delay`、减少调用次数
（`fetch` 不使用 `--min-interval`；批量调用请自己控制间隔），或用
`fallback_to_local=True` / `generate_username()` 走本地生成。

**Q：规则会变吗？**
会。`python scripts/verify_rules.py` 做关键字冒烟检查；复核流程见
[rules.md](rules.md)。

**Q：能自动提交注册吗？**
库不会自行提交：`prepare_registration()` 只准备数据。但**显式触发即提交**——
API 调用 `submit_registration()`，或运行 `gen4399 submit` / `gen4399 batch` /
`scripts/make_account.py`，都会直接发送注册请求。支持 `web` 与 `unified` 两条路径（web 用 GET，
unified 用 POST）；请只使用本人真实身份、
遵守 4399 用户协议。项目早期记录（2026-11-08）中两条路径都曾建号成功，但那只是
当时的历史记录，不是当前保证；请以结果判定和登录 `https://u.4399.com/` 为准。

**Q：web 路径现在怎么提交？**
按浏览器流程：先 GET `user/reg.php`，再 GET
`/user/?_c=reg&_a=checkUser&type=user` 校验用户名（`state=false` 时返回
`kind="rejected"`、`endpoint` 是校验接口，不再发送注册 GET）；通过后用 GET
`/user/?_c=login&_a=checkUser` 取 `encryptCode`，DES 加密密码，再 GET
`/user/?_c=reg&jsoncallback=<cb>&<query>`（表单字段全在 query）。返回 `code=200`
时取图、识别、GET `verifyCode`；通过后重新取 `encryptCode`、重新加密，再带
`chk_code` 的 GET 重提交。`unified` 仍是 `POST /ptlogin/register.do`。

**Q：unified 会提交实名信息吗？**
会，默认就提交：`UNIFIED_SEND_REALNAME=True`，`realname`/`idcard` 与
`password`/`passwordveri` 一起走 AES-256-CBC（默认 `encrypted_fields` 4 个）。
`web` 路径则把 `true_name`/`sfz` 明文放在 GET query（URL/代理日志可见）、只有密码用 DES。
相对而言 `unified` 的 PII 处理好一些，但 AES 口令公开在前端 JS 中，
**AES 本身不构成机密性保护**。

确实想建「不实名」账号时：
```python
from gen4399 import configure
configure(unified_send_realname=False)     # 或：gen4399.submit.UNIFIED_SEND_REALNAME = False
```
payload 会去掉姓名/身份证（`encrypted_fields` 变 2 个）。注意
`reg_eula_agree`/`autoLogin`/`fCaptcha` 等 13 个字段无论如何都要剔除，否则历史
记录中会回到空白提示页。

**Q：遇到图形验证码怎么办？**
传 `captcha` 回调：`submit_registration(..., captcha=solver, captcha_attempts=3)`。
两条路径都支持；库里自带多种现成实现：

- `matcher_captcha_solver()`（`--captcha-matcher`）：内置 60×30 模板识别器
  （25 个手扣字形模板），适用于 `unified` 验证码；需要本机 ImageMagick 解码。
- `learning_captcha_solver()`（`--captcha-learn`）：web 150×45 自学习字库
  （骨架化 + chamfer 最近邻）；种子字库实际为 29 个字符 / 414 个字形，
  `default_bank_path()` 为 `~/.gen4399/web_captcha_bank.json`；需要 ImageMagick 解码。
  用户字库不存在时 `WebCaptchaBank()` 会把种子读进内存作为初始样本，但 `path`
  仍指向用户字库；`save()` / `feedback()` 写的是用户字库，不会改写包内种子。
- `command_captcha_solver(cmd)`（`--captcha-cmd`）：图片走 stdin，stdout 首行作为结果。
- `prompt_captcha_solver()`（`--captcha-prompt`）：存图 + 人工输入，配合
  `--captcha-zoom 6~8` 放大。
- `auto_captcha_solver()`（`--captcha-auto`）：内置模板识别器 → 本机 OCR
  （`tesseract`）→ 人工输入。

不传回调时遇到验证码只返回 `kind="captcha"`，不会建号。web 与 unified 的验证码
字形不通用：不要把 web 的图套 unified 的 60×30 模板。

**Q：`prepare` 和 `submit` 有什么区别？会提交吗？**
`prepare` / `prepare_registration()` / `form build` 只准备数据（生成用户名与密码、
查重、校验、组装字段），不发送注册请求，也不建号；它默认仍会联网查重
（`verify_username=False` 或 `--offline` 可跳过）。`submit` / `submit_registration()`
则会真正提交注册：显式调用 API 或运行 submit/batch/make_account 命令就会发送注册请求。

**Q：注册请求超时/失败会自动重试吗？**
不会。web 的注册 GET 用 `RemoteSession.get_once()`、unified 的注册 POST 也只尝试
一次，避免服务端其实已建号却被重复提交；超时后请先尝试登录确认。普通只读 GET
（注册页、用户名校验、encryptCode、验证码图、verifyCode、unified 的 regFrame）
仍按 GET 重试策略执行。唯一例外是服务端明确限流（`kind="throttled"`，如 `202` +
「请稍后再试~」）：它表示没有建号，`submit_registration` 默认整体退避重试 1 次
（`throttle_retries=1`、首次等 20 秒）；可传 `throttle_retries=0` 关闭。

**Q：结果 `unknown` 是什么意思？**
服务端响应无法明确判定成功/失败（例如信息不完整、空白提示页、非预期 HTML）。
`unknown` 不代表失败：请登录 `https://u.4399.com/` 确认，不要立即重跑；
很可能已经建号。

**Q：`batch` 的账号文件/断点续跑怎么用？**
CLI 用 `--output-file accounts.json`，或用 Python API
`run_batch(..., output="accounts.json")`。只有传了 `output`，且文件里存在
`idcard_hash` 相同、`ok` 为真的记录时才会跳过身份；`success`/`unknown` 结果会在
提交后立即追加（含明文密码，0600）。`batch --offline` 会传给
`run_batch(verify_username=False)` 跳过 prepare 阶段查重；`batch` 调用即提交（每个身份都会发送
注册请求）。`--output DIR` 另写汇总 `batch.json`。
详见 [README](../README.md) 的批量一节。

**Q：`--timeout` / `--retries` 对哪些命令生效？**
`accounts check`、`captcha fetch` 与 `login`、`batch` 都读取这些重试参数。
`--min-interval` 只在 `prepare` / `submit` / `account` 与生成用户名且带 `--verify` 的
`generate` 中 sleep；`batch` 用 `--interval/--jitter`。`generate` 没有 `--offline`，
`--verify` 会联网。`login` / `batch` 的 `--output DIR` 分别写 `login.json` /
`batch.json`。其它以源码和 `--help` 为准。

**Q：CLI 的 `generate` 会保证不重复吗？**
不会。CLI 的 `generate` / `-u` 批量没有启用 `unique`，`--account` 也没有跨账号去重。
库 API 的 `generate_many(..., unique=True)` / `generate_usernames(..., unique=True)`
才会保证互不重复；也可以自己用输出结果去重。

**Q：为什么 `--account` 直接打印密码？**
`--account` 是交互式生成账号的命令，设计上会直接输出用户名和密码；`--json` 也含
`password`。它没有 `--show-pii` 门控；请注意终端记录/日志。需要更保守的用法时，
用 `generate`/`generate_username` 生成后再自行控制展示，或参考
[SECURITY.md](../SECURITY.md) 的 PII 说明。

**Q：仓库现在包含哪些实现？**
当前仓库只包含纯 Python 包、CLI、脚本、测试与文档。此前的其他形态（图形界面 /
移动端 / 其他语言移植）已在 2026-12-31 移除，变更记录见
[CHANGELOG.md](../CHANGELOG.md)。本库不驱动浏览器，也不提供密码预校验接口。

**Q：`docs/notes/` 里的审查记录还能用吗？**
那是项目早期的历史自审记录，文件路径、行号、测试/覆盖率数字只代表当时快照；
其中可能提到已经不存在的文件（例如当时的单文件 `remote.py`）。保留原结论不改写，
当前状态请看源码、[project-overview.md](project-overview.md) 与 CHANGELOG。

---

返回 [README](../README.md)。相关：[提交协议](submit.md)、[规则](rules.md)。
