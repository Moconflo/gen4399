"""CLI 图形验证码参数测试：``--captcha-*`` 的解析、透传与退出码。

大部分用例把 ``prepare_registration`` / ``submit_registration`` 打桩，不联网、
不建号；一个用例让打桩的 ``submit_registration`` 抛 ``ValueError``，另一个
用例故意不 mock 提交层，用真实的库内校验验证 ``--captcha-attempts 0/-1``
会以退出码 2 结束。覆盖子命令 ``submit`` 与 legacy flag 两种入口。
"""

import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from gen4399 import cli
from gen4399.submit import SubmitResult

VALID_ID = "460206194611192084"

_MODULE_TMP = None
_MODULE_CWD = None


def setUpModule():
    """在空的临时目录中跑，避免读到用户本地的 ./sfz.txt。"""
    global _MODULE_TMP, _MODULE_CWD
    _MODULE_CWD = os.getcwd()
    _MODULE_TMP = tempfile.TemporaryDirectory()
    os.chdir(_MODULE_TMP.name)


def tearDownModule():
    if _MODULE_CWD is not None:
        os.chdir(_MODULE_CWD)
    if _MODULE_TMP is not None:
        _MODULE_TMP.cleanup()


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def _submit_result(**kwargs):
    base = dict(
        ok=True,
        kind="success",
        message="注册成功",
        username="abc12345",
        path="web",
        app_id="",
        endpoint="https://web.4399.com/user/?_c=reg",
        encrypted_fields=("login_password", "relogin_pwd"),
        login_cookies=(),
        field_names=("login_name",),
    )
    base.update(kwargs)
    return SubmitResult(**base)


def _identity_args():
    return ["--realname", "张三", "--idcard", VALID_ID]


class TestCaptchaParser(unittest.TestCase):
    """子命令与 legacy flag 入口都要解析同样的 ``--captcha-*`` 参数。

    本类覆盖 ``--captcha-prompt`` / ``--captcha-cmd`` / ``--captcha-dir`` /
    ``--captcha-attempts`` 的默认值与显式值，以及 attempts 非整数时的报错。
    """

    def assert_defaults(self, args):
        self.assertFalse(args.captcha_prompt)
        self.assertIsNone(args.captcha_cmd)
        self.assertIsNone(args.captcha_dir)
        self.assertEqual(args.captcha_attempts, 3)

    def test_subcommand_defaults(self):
        args = cli.build_subcommand_parser().parse_args(["submit"])
        self.assert_defaults(args)

    def test_legacy_defaults(self):
        args = cli.build_parser().parse_args([])
        self.assert_defaults(args)

    def test_subcommand_flags(self):
        args = cli.build_subcommand_parser().parse_args([
            "submit",
            "--captcha-prompt",
            "--captcha-cmd", "tesseract stdin stdout",
            "--captcha-dir", "caps",
            "--captcha-attempts", "5",
        ])
        self.assertTrue(args.captcha_prompt)
        self.assertEqual(args.captcha_cmd, "tesseract stdin stdout")
        self.assertEqual(args.captcha_dir, "caps")
        self.assertEqual(args.captcha_attempts, 5)

    def test_legacy_flags(self):
        args = cli.build_parser().parse_args([
            "--submit",
            "--captcha-prompt",
            "--captcha-cmd", "ocr",
            "--captcha-dir", "caps",
            "--captcha-attempts", "2",
        ])
        self.assertTrue(args.captcha_prompt)
        self.assertEqual(args.captcha_cmd, "ocr")
        self.assertEqual(args.captcha_dir, "caps")
        self.assertEqual(args.captcha_attempts, 2)

    def test_attempts_must_be_int(self):
        with self.assertRaises(SystemExit) as ctx:
            with contextlib.redirect_stderr(io.StringIO()):
                cli.build_subcommand_parser().parse_args(
                    ["submit", "--captcha-attempts", "abc"]
                )
        self.assertEqual(ctx.exception.code, 2)


class TestSubmitCaptchaWiring(unittest.TestCase):
    """``_cmd_submit`` 把 captcha solver 与轮数原样传给 ``submit_registration``。

    同时校验 solver 工厂收到的参数、工厂报错时退出码 2、结果里验证码轮次的
    展示，以及需要验证码但没有 solver 时的提示。
    """

    def setUp(self):
        p1 = mock.patch(
            "gen4399.cli.prepare_registration", return_value=mock.Mock()
        )
        self.prepare = p1.start()
        self.addCleanup(p1.stop)
        p2 = mock.patch(
            "gen4399.cli.submit_registration", return_value=_submit_result()
        )
        self.submit = p2.start()
        self.addCleanup(p2.stop)
        self.solver = mock.Mock()

    def test_defaults_pass_none_and_three(self):
        code, _, _ = run(["submit", "--offline", *_identity_args()])
        self.assertEqual(code, 0)
        kwargs = self.submit.call_args.kwargs
        self.assertIsNone(kwargs["captcha"])
        self.assertEqual(kwargs["captcha_attempts"], 3)

    def test_prompt_and_dir_wired(self):
        with mock.patch(
            "gen4399.cli._make_captcha_solver", return_value=self.solver
        ) as factory:
            code, _, _ = run([
                "submit", "--offline", "--captcha-prompt",
                "--captcha-dir", "/tmp/caps",
                "--captcha-attempts", "5",
                *_identity_args(),
            ])
        self.assertEqual(code, 0)
        factory.assert_called_once_with(
            prompt=True, command=None, directory="/tmp/caps", auto=False, matcher=False, zoom=1, learn=None
        )
        kwargs = self.submit.call_args.kwargs
        self.assertIs(kwargs["captcha"], self.solver)
        self.assertEqual(kwargs["captcha_attempts"], 5)

    def test_command_wired(self):
        with mock.patch(
            "gen4399.cli._make_captcha_solver", return_value=self.solver
        ) as factory:
            code, _, _ = run([
                "submit", "--offline", "--captcha-cmd", "echo hi",
                *_identity_args(),
            ])
        self.assertEqual(code, 0)
        factory.assert_called_once_with(
            prompt=False, command="echo hi", directory=None, auto=False, matcher=False, zoom=1, learn=None
        )
        self.assertIs(self.submit.call_args.kwargs["captcha"], self.solver)

    def test_legacy_flags_wired(self):
        with mock.patch(
            "gen4399.cli._make_captcha_solver", return_value=self.solver
        ) as factory:
            code, _, _ = run([
                "--submit", "--offline", "--captcha-prompt",
                "--captcha-attempts", "2",
                *_identity_args(),
            ])
        self.assertEqual(code, 0)
        factory.assert_called_once_with(
            prompt=True, command=None, directory=None, auto=False, matcher=False, zoom=1, learn=None
        )
        kwargs = self.submit.call_args.kwargs
        self.assertIs(kwargs["captcha"], self.solver)
        self.assertEqual(kwargs["captcha_attempts"], 2)

    def test_solver_factory_oserror_exit_2(self):
        with mock.patch(
            "gen4399.cli._make_captcha_solver",
            side_effect=OSError("目录不可写"),
        ):
            code, _, err = run(["submit", "--offline", *_identity_args()])
        self.assertEqual(code, 2)
        self.assertIn("目录不可写", err)
        self.assertNotIn("Traceback", err)
        self.submit.assert_not_called()
        self.prepare.assert_not_called()

    def test_valueerror_from_submit_exit_2(self):
        """CLI 在 try 里调用 ``submit_registration``，``ValueError`` 被转成退出码 2。"""
        self.submit.side_effect = ValueError("captcha_attempts 必须是 >= 1 的 int")
        code, _, err = run([
            "submit", "--offline", "--captcha-attempts", "0",
            *_identity_args(),
        ])
        self.assertEqual(code, 2)
        self.assertIn("captcha_attempts", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(self.submit.call_args.kwargs["captcha_attempts"], 0)

    def test_success_prints_captcha_rounds(self):
        self.submit.return_value = _submit_result(
            ok=True, kind="success", message="注册成功",
            captcha_attempts=2,
        )
        code, out, _ = run(
            ["submit", "--offline", *_identity_args()]
        )
        self.assertEqual(code, 0)
        self.assertIn("验证码轮次: 2", out)

    def test_hint_when_captcha_without_solver(self):
        self.submit.return_value = _submit_result(
            ok=False, kind="captcha", message="需要图形验证码",
        )
        code, out, _ = run(
            ["submit", "--offline", *_identity_args()]
        )
        self.assertEqual(code, 1)
        self.assertIn("FAIL[captcha]", out)
        self.assertIn("--captcha-prompt", out)
        self.assertIn("--captcha-cmd", out)

    def test_no_hint_when_solver_given(self):
        self.submit.return_value = _submit_result(
            ok=False, kind="captcha", message="需要图形验证码",
        )
        with mock.patch(
            "gen4399.cli._make_captcha_solver", return_value=self.solver
        ):
            code, out, _ = run([
                "submit", "--offline", "--captcha-prompt",
                *_identity_args(),
            ])
        self.assertEqual(code, 1)
        self.assertIn("FAIL[captcha]", out)
        self.assertNotIn("提示:", out)


class TestSubmitCaptchaValidation(unittest.TestCase):
    """不 mock 提交层：``--captcha-attempts`` 为 0/-1 时由真实校验以退出码 2 结束。"""

    def test_zero_or_negative_attempts_exit_2(self):
        for value in ("0", "-1"):
            with self.subTest(value=value):
                code, out, err = run([
                    "submit", "--offline", "--form-path", "web",
                    "--captcha-attempts", value,
                    *_identity_args(),
                ])
                self.assertEqual(code, 2)
                self.assertIn("captcha_attempts", err)
                self.assertNotIn("Traceback", err)
                # 校验在提交前就失败，不应产生任何结果行
                self.assertNotIn("OK: 注册成功", out)
                self.assertNotIn("FAIL[", out)


if __name__ == "__main__":
    unittest.main()
