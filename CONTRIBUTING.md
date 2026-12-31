# Contributing

## 开发环境

```bash
pip install -e ".[dev]"
pre-commit install          # 可选
```

当前仓库只包含纯 Python 实现；运行时保持零第三方依赖，新增第三方库只能进
`dev` extra。

## 提交前

```bash
ruff check .
python -m pytest
python -m coverage run --branch -m pytest -q && python -m coverage report
python -m pytest --doctest-modules gen4399 -q
mypy gen4399                # 目前为观察项，尽量保持无新增错误
python scripts/verify_rules.py   # 规则相关改动时再跑（联网 GET）
```

- `pyproject.toml` 的 coverage 阈值是 90；`coverage report` 会按该阈值退出。
- 测试以 `unittest.TestCase` 为主；`tests/test_properties.py` 依赖
  pytest/hypothesis，当前环境未安装 pytest 时用 unittest 运行会因导入该文件报
  `ModuleNotFoundError`，这是测试环境预期现象。请尽量在装有 `dev` extra 的环境跑全量。
- 测试不联网（HTTP 均打桩）；`scripts/verify_rules.py` 是唯一会主动联网的检查脚本，
  需要时手动运行。

## 代码约定

- 零运行时依赖（只用标准库）；新增第三方库只能进 `dev` extra。
- 公共 API 变更要更新 `README.md`、`CHANGELOG.md` 与 `__init__.__all__`；
  当前顶层 `__all__` 46 个名字只是当前快照，改动后请同步测试与文档。
- 涉及 PII 的输出必须默认打码，禁止写入日志。新增/修改脱敏逻辑时同时更新
  `SECURITY.md` 与 `README.md` 的「安全与合规」；注意当前已知的姓名/QQ/账号
  文件等打码边界。
- 新增注册路径：在 `forms.py` 加 `RegistrationForm` 并登记到 `FORMS`，补字段与校验
  测试；提交流程放在 `gen4399/submit/`，同时更新 `docs/submit.md`、`docs/rules.md`
  与 CLI 的 `--form-path` 选项。
- 规则变化：按 `docs/rules.md` 的流程更新并跑 `scripts/verify_rules.py`。
- 保留 doctest：网络/IO/交互示例用 `# doctest: +SKIP` 标记；不要为了让示例跑通而改
  断言或删除跳过标记，除非同步修正示例本身。
- 代码注释与 docstring 要以**可执行代码**为准：不要声称与实现相反的默认值或行为
  （例如验证码是否内置识别器、`UNIFIED_SEND_REALNAME` 的默认值、字段数量）。
- 文档以源码为唯一事实来源：默认值、字段数、端点、CLI 选项、兼容性声明都先读对应
  源码（`gen4399/__init__.py`、`constants.py`、各函数签名、`cli.py` 的
  `build_parser()` / `build_subcommand_parser()`）。无法从代码/配置核实的历史实测
  数字（覆盖率、识别准确率、建号结果等）要么删除，要么明确标注为历史记录。
- 当前文档不保留其他形态实现的说明；历史变更统一记录在 `CHANGELOG.md`，早期自审
  记录在 `docs/notes/`，不要改写其中的历史结论，只能加注说明其历史性质。
- 提交相关文档写明“调用即提交”：`prepare` / `prepare_registration()` 只准备，
  `submit_registration()` 与 `submit` / `batch` / `make_account.py` 调用即提交；
  `accounts dedupe` 总是原地重写，`--json` 输出 `{before, after, removed}`。

## 提交信息

建议 Conventional Commits：`feat(...)` / `fix(...)` / `docs(...)` / `test(...)` /
`build(...)`。只改文档时请在提交信息里写清范围（例如 `docs: 以 3.31.2 源码为准重写
README 与 docs`）。
