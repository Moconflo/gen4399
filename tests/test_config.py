"""``gen4399.configure`` 全局开关测试。

覆盖 ``unified_send_realname`` 默认开启、关闭后同步到
``gen4399.submit.UNIFIED_SEND_REALNAME``、无参调用保持当前值，以及关闭后
unified 提交的加密字段由 4 个变成 2 个。每个用例结束后恢复默认开启。

``test_affects_payload`` 用假的 ``RemoteSession`` 让 ``regFrame.do`` 返回带
``sec=1`` 的表单、注册 POST 返回成功页；``submit_registration`` 调用即提交，
因此不会碰到真实网络。
"""

import unittest
from unittest import mock

import gen4399
from gen4399 import submit as submit_module
from gen4399.remote import _http

#: 假的 regFrame.do 表单：sec=1，包含四个待加密的敏感字段。
REG_FORM_HTML = """<!DOCTYPE html>
<html><body>
<form id="reg_form" name="reg_form" method="post"
      action="/ptlogin/register.do">
  <input type="hidden" name="sec" value="1"/>
  <input type="hidden" name="password" value=""/>
  <input type="hidden" name="passwordveri" value=""/>
  <input type="hidden" name="realname" value=""/>
  <input type="hidden" name="idcard" value=""/>
  <input type="text" name="username" value=""/>
</form>
</body></html>"""

#: unified 注册成功页的简化版（isAutoRegSuccess 标记）。
SUCCESS_HTML = (
    "<html><script>window.parent.isAutoRegSuccess=true;</script></html>"
)


class FakeSession:
    """假 ``RemoteSession``：GET 返回 regFrame 表单，POST 返回成功页。"""

    def __init__(self, *, timeout=None, policy=None):
        self.timeout = timeout
        self.policy = policy
        self.cookies = {}
        self.referer = None
        self.extra_headers = {}
        self.proxy = None
        self.get_calls = []
        self.post_calls = []

    def get(self, url):
        self.get_calls.append(url)
        return _http.HttpResponse(
            status=200,
            url=url,
            headers={"Content-Type": "text/html"},
            body=REG_FORM_HTML,
            raw=REG_FORM_HTML.encode("utf-8"),
        )

    def post(self, url, data):
        self.post_calls.append((url, dict(data)))
        return _http.HttpResponse(
            status=200,
            url=url,
            headers={"Content-Type": "text/html"},
            body=SUCCESS_HTML,
            raw=SUCCESS_HTML.encode("utf-8"),
        )


class TestConfigure(unittest.TestCase):
    def tearDown(self):
        gen4399.configure(unified_send_realname=True)

    def test_default_is_true(self):
        self.assertTrue(gen4399.current_config()["unified_send_realname"])

    def test_toggle_off(self):
        config = gen4399.configure(unified_send_realname=False)
        self.assertFalse(config["unified_send_realname"])
        self.assertFalse(submit_module.UNIFIED_SEND_REALNAME)

    def test_toggle_back_on(self):
        gen4399.configure(unified_send_realname=False)
        gen4399.configure(unified_send_realname=True)
        self.assertTrue(submit_module.UNIFIED_SEND_REALNAME)

    def test_none_leaves_unchanged(self):
        gen4399.configure(unified_send_realname=False)
        config = gen4399.configure()
        self.assertFalse(config["unified_send_realname"])

    def test_affects_payload(self):
        from gen4399 import RegistrationProfile, prepare_registration
        from gen4399.submit import submit_registration

        profile = RegistrationProfile("王五", "110105198803121893")
        bundle = prepare_registration(profile, path="unified", verify_username=False)

        with mock.patch("gen4399.submit._http.RemoteSession", FakeSession):
            gen4399.configure(unified_send_realname=False)
            without_realname = submit_registration(bundle)
            self.assertEqual(len(without_realname.encrypted_fields), 2)

            gen4399.configure(unified_send_realname=True)
            with_realname = submit_registration(bundle)
            self.assertEqual(len(with_realname.encrypted_fields), 4)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
