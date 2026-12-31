"""CLI 的 ``batch`` 与 ``captcha`` 子命令测试。

``batch`` 打桩 ``run_batch`` 与身份加载，覆盖调用即提交的成功/失败退出码、
``--json`` 输出、``-c`` 对身份数量的截断、``--output-file`` 与 ``--offline``
转发，以及 ``--output`` 写 ``batch.json``；没有 ``--yes`` / ``--dry-run``
开关，因此命令里不再传这些参数。``captcha`` 覆盖 ``solve``、``label`` 写入
字库、``label`` 目录缺失退出 2、``fetch`` 保存图片、抓不到图片时退出 1，
以及 ``fetch`` 把超时/重试参数传给 ``RemoteSession``。
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gen4399 import cli
from gen4399.batch import BatchItem, BatchSummary

ID_A = "460206194611192084"


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TestBatchCommand(unittest.TestCase):
    def _summary(self, ok=True):
        return BatchSummary(
            items=[BatchItem(1, "user1", "success" if ok else "rejected", ok, "msg")]
        )

    def test_submits_immediately_without_yes(self):
        with mock.patch("gen4399.batch.run_batch",
                        return_value=self._summary()) as runner, \
             mock.patch("gen4399.cli._load_identity_profiles",
                        return_value=[mock.Mock(idcard=ID_A)]):
            code, _, err = run([
                "batch", "--offline", "--realname", "张三", "--idcard", ID_A,
                "--interval", "0",
            ])
        self.assertEqual(code, 0)
        runner.assert_called_once()
        self.assertNotIn("dry_run", runner.call_args.kwargs)
        self.assertIn("警告", err)

    def test_success_exit_0_and_json(self):
        with mock.patch("gen4399.batch.run_batch", return_value=self._summary()), \
             mock.patch("gen4399.cli._load_identity_profiles",
                        return_value=[mock.Mock(idcard=ID_A)]):
            code, out, _ = run([
                "batch", "--offline", "--realname", "张三", "--idcard", ID_A,
                "--interval", "0", "--json",
            ])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["success"], 1)

    def test_failure_exit_1(self):
        with mock.patch("gen4399.batch.run_batch",
                        return_value=self._summary(ok=False)), \
             mock.patch("gen4399.cli._load_identity_profiles",
                        return_value=[mock.Mock(idcard=ID_A)]):
            code, _, _ = run([
                "batch", "--offline", "--realname", "张三", "--idcard", ID_A,
                "--interval", "0",
            ])
        self.assertEqual(code, 1)

    def test_count_limits_profiles(self):
        profiles = [mock.Mock(idcard=ID_A) for _ in range(5)]
        with mock.patch("gen4399.batch.run_batch",
                        return_value=self._summary()) as runner, \
             mock.patch("gen4399.cli._load_identity_profiles",
                        return_value=profiles):
            run([
                "batch", "--offline", "--realname", "张三", "--idcard", ID_A,
                "--interval", "0", "-c", "2",
            ])
        self.assertEqual(len(runner.call_args.args[0]), 2)

    def test_output_file_and_offline_forwarded(self):
        with mock.patch("gen4399.batch.run_batch",
                        return_value=self._summary()) as runner, \
             mock.patch("gen4399.cli._load_identity_profiles",
                        return_value=[mock.Mock(idcard=ID_A)]):
            code, _, _ = run([
                "batch", "--offline", "--realname", "张三", "--idcard", ID_A,
                "--interval", "0", "--output-file", "acc.json",
            ])
        self.assertEqual(code, 0)
        self.assertEqual(runner.call_args.kwargs["output"], "acc.json")
        self.assertIs(runner.call_args.kwargs["verify_username"], False)
        self.assertNotIn("dry_run", runner.call_args.kwargs)

    def test_removed_yes_and_dry_run_are_rejected(self):
        for flag in ("--yes", "--dry-run"):
            with self.subTest(flag=flag):
                with self.assertRaises(SystemExit) as ctx:
                    with contextlib.redirect_stderr(io.StringIO()):
                        cli.build_subcommand_parser().parse_args(["batch", flag])
                self.assertEqual(ctx.exception.code, 2)

    def test_output_dir_writes_summary(self):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch("gen4399.batch.run_batch",
                        return_value=self._summary()), \
             mock.patch("gen4399.cli._load_identity_profiles",
                        return_value=[mock.Mock(idcard=ID_A)]):
            code, _, _ = run([
                "batch", "--offline", "--realname", "张三", "--idcard", ID_A,
                "--interval", "0", "--json", "--output", tmp,
            ])
            files = list(Path(tmp).glob("batch.json"))
            data = json.loads(files[0].read_text())
        self.assertEqual(code, 0)
        self.assertEqual(len(files), 1)
        self.assertEqual(data["success"], 1)


class TestCaptchaCommand(unittest.TestCase):
    def test_solve(self):
        with mock.patch(
            "gen4399.captcha_web.learning_captcha_solver",
            return_value=lambda img: "ABCD",
        ):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "c.png"
                path.write_bytes(b"x")
                code, out, _ = run(["captcha", "solve", str(path)])
        self.assertEqual(code, 0)
        self.assertIn("ABCD", out)

    def test_label_writes_bank(self):
        glyphs = [[[1, 2]], [[3, 4]], [[5, 6]], [[7, 8]]]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "imgs"
            src.mkdir()
            (src / "a.png").write_bytes(b"x")
            bank_path = Path(tmp) / "bank.json"
            with mock.patch(
                "gen4399.captcha_web.segment_glyphs", return_value=glyphs
            ), mock.patch("builtins.input", return_value="ABCD"):
                code, out, _ = run([
                    "captcha", "label", str(src), "--bank", str(bank_path),
                ])
            self.assertEqual(code, 0)
            self.assertTrue(bank_path.exists())
            self.assertIn("已标注 1 张", out)

    def test_label_missing_dir(self):
        code, _, err = run(["captcha", "label", "/nonexistent-dir-xyz"])
        self.assertEqual(code, 2)
        self.assertIn("错误", err)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()


class TestCaptchaFetch(unittest.TestCase):
    def test_fetch_saves_images(self):
        response = mock.Mock(status=200, raw=b"x" * 800)
        session = mock.Mock()
        session.get.return_value = response
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "gen4399.remote._http.RemoteSession", return_value=session
        ):
            code, out, _ = run([
                "captcha", "fetch", "--count", "2", "--dir", tmp, "--interval", "0",
            ])
            files = sorted(Path(tmp).glob("cap_*.png"))
        self.assertEqual(code, 0)
        self.assertEqual(len(files), 2)

    def test_fetch_nothing_saved_exit_1(self):
        session = mock.Mock()
        session.get.return_value = mock.Mock(status=500, raw=b"")
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "gen4399.remote._http.RemoteSession", return_value=session
        ):
            code, _, _ = run([
                "captcha", "fetch", "--count", "1", "--dir", tmp, "--interval", "0",
            ])
        self.assertEqual(code, 1)

    def test_fetch_uses_timeout_and_retry_policy(self):
        session = mock.Mock()
        session.get.return_value = mock.Mock(status=500, raw=b"")
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "gen4399.remote._http.RemoteSession", return_value=session
        ) as session_cls:
            run([
                "captcha", "fetch", "--count", "1", "--dir", tmp,
                "--interval", "0", "--timeout", "3", "--retries", "4",
            ])
        kwargs = session_cls.call_args.kwargs
        self.assertEqual(kwargs["timeout"], 3)
        self.assertEqual(kwargs["policy"].attempts, 4)
