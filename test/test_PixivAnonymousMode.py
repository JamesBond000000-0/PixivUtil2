#!C:/Python37-32/python
# -*- coding: UTF-8 -*-

import unittest
from types import SimpleNamespace
from unittest import mock

import common.PixivConstant as PixivConstant

PixivConstant.PIXIVUTIL_LOG_FILE = 'pixivutil.test.log'

import PixivUtil2  # noqa: E402
import common.PixivConfig as PixivConfig  # noqa: E402
from common.PixivException import PixivException  # noqa: E402


class FakeBrowser:
    def __init__(self, cookie_result=False, raises=False):
        self.cookie_result = cookie_result
        self.raises = raises
        self.cookie_called = False
        self.cleared = False
        self._myId = 0
        self._username = ""
        self._password = ""

    def loginUsingCookie(self, login_cookie=None):
        self.cookie_called = True
        if self.raises:
            raise RuntimeError("network down")
        return self.cookie_result

    def clearCookie(self):
        self.cleared = True


class AnonymousModeTestCase(unittest.TestCase):
    def setUp(self):
        self._old_config = PixivUtil2.__config__
        self._old_browser = PixivUtil2.__br__

    def tearDown(self):
        PixivUtil2.__config__ = self._old_config
        PixivUtil2.__br__ = self._old_browser

    def _setup(self, no_login, cookie="", browser=None):
        PixivUtil2.__config__ = SimpleNamespace(noLogin=no_login, cookie=cookie)
        PixivUtil2.__br__ = browser or FakeBrowser()


class TestConfigDefault(AnonymousModeTestCase):
    def test_no_login_defaults_to_false(self):
        self.assertFalse(PixivConfig.PixivConfig().noLogin)


class TestDoLogin(AnonymousModeTestCase):
    def test_anonymous_without_cookie_skips_login(self):
        browser = FakeBrowser()
        self._setup(True, "", browser)
        self.assertTrue(PixivUtil2.doLogin(None, None))
        self.assertFalse(browser.cookie_called)

    def test_anonymous_cookie_success_is_logged_in(self):
        browser = FakeBrowser(cookie_result=True)
        self._setup(True, "PHPSESSID=abc", browser)
        self.assertTrue(PixivUtil2.doLogin(None, None))
        self.assertTrue(browser.cookie_called)

    def test_anonymous_cookie_failure_falls_back(self):
        browser = FakeBrowser(cookie_result=False)
        self._setup(True, "PHPSESSID=expired", browser)
        self.assertTrue(PixivUtil2.doLogin(None, None))
        self.assertTrue(browser.cleared)
        self.assertEqual(0, browser._myId)

    def test_anonymous_cookie_exception_falls_back(self):
        browser = FakeBrowser(raises=True)
        self._setup(True, "PHPSESSID=broken", browser)
        self.assertTrue(PixivUtil2.doLogin(None, None))
        self.assertTrue(browser.cleared)

    def test_no_anonymous_without_cookie_still_fails(self):
        browser = FakeBrowser()
        self._setup(False, "", browser)
        self.assertFalse(PixivUtil2.doLogin(None, None))
        self.assertFalse(browser.cookie_called)

    def test_no_anonymous_cookie_failure_still_fails(self):
        self._setup(False, "PHPSESSID=expired", FakeBrowser(cookie_result=False))
        self.assertFalse(PixivUtil2.doLogin(None, None))

    def test_no_anonymous_exception_still_raises(self):
        self._setup(False, "PHPSESSID=broken", FakeBrowser(raises=True))
        with self.assertRaises(PixivException) as context:
            PixivUtil2.doLogin(None, None)
        self.assertEqual(PixivException.CANNOT_LOGIN, context.exception.errorCode)

    def test_username_and_password_are_stored(self):
        browser = FakeBrowser(cookie_result=True)
        self._setup(True, "PHPSESSID=abc", browser)
        PixivUtil2.doLogin("secret", "user")
        self.assertEqual("user", browser._username)
        self.assertEqual("secret", browser._password)


class TestLoginGuards(AnonymousModeTestCase):
    def test_is_anonymous_when_no_account(self):
        self._setup(True, "", FakeBrowser())
        self.assertTrue(PixivUtil2.is_anonymous_mode())

    def test_not_anonymous_when_cookie_login_worked(self):
        browser = FakeBrowser()
        browser._myId = 12345
        self._setup(True, "PHPSESSID=abc", browser)
        self.assertFalse(PixivUtil2.is_anonymous_mode())

    def test_not_anonymous_without_no_login(self):
        self._setup(False, "", FakeBrowser())
        self.assertFalse(PixivUtil2.is_anonymous_mode())

    def test_require_login_blocks_account_features(self):
        self._setup(True, "", FakeBrowser())
        with mock.patch.object(PixivUtil2.PixivHelper, 'print_and_log') as log:
            self.assertFalse(PixivUtil2.require_login("Download bookmarks (6)"))
        log.assert_called_once()

    def test_require_login_allows_account_features_when_logged_in(self):
        browser = FakeBrowser()
        browser._myId = 12345
        self._setup(True, "PHPSESSID=abc", browser)
        self.assertTrue(PixivUtil2.require_login("Download bookmarks (6)"))


if __name__ == '__main__':
    unittest.main()


class TestAnonymousImageInfo(AnonymousModeTestCase):
    def test_artist_is_built_from_artwork_payload_without_member_request(self):
        with open('test_data/test-image-info-32039274.json', encoding='utf-8') as f:
            page = f.read()

        browser = mock.Mock()
        browser._config.noLogin = True
        with mock.patch('common.PixivBrowserFactory.getBrowser', return_value=browser):
            from model.PixivImage import PixivImage
            image = PixivImage(32039274, page)

        self.assertEqual(341433, image.artist.artistId)
        self.assertEqual('Nardack', image.artist.artistName)
        self.assertEqual('nardack', image.artist.artistToken)
        self.assertEqual(32039274, image.artist.reference_image_id)
        browser.getMemberPage.assert_not_called()
