#!C:/Python37-32/python
# -*- coding: UTF-8 -*-

import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import common.PixivConstant as PixivConstant

PixivConstant.PIXIVUTIL_LOG_FILE = 'pixivutil.test.log'

import common.PixivConfig as PixivConfig  # noqa: E402
import common.PixivHelper as PixivHelper  # noqa: E402
import handler.PixivDownloadHandler as PixivDownloadHandler  # noqa: E402


ORIGINAL_URL = "https://i.pximg.net/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg"


class TestApplyImageProxy(unittest.TestCase):
    def _config(self, proxy):
        return SimpleNamespace(imageProxy=proxy)

    def test_proxy_disabled_returns_original(self):
        self.assertEqual(ORIGINAL_URL, PixivHelper.apply_image_proxy(ORIGINAL_URL, self._config("")))
        self.assertEqual(ORIGINAL_URL, PixivHelper.apply_image_proxy(ORIGINAL_URL, None))
        self.assertEqual(ORIGINAL_URL, PixivHelper.apply_image_proxy(ORIGINAL_URL, self._config("   ")))

    def test_rewrites_pximg_net(self):
        result = PixivHelper.apply_image_proxy(ORIGINAL_URL, self._config("https://i.pixiv.re"))
        self.assertEqual("https://i.pixiv.re/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg", result)

    def test_trailing_slash_in_proxy(self):
        result = PixivHelper.apply_image_proxy(ORIGINAL_URL, self._config("https://i.pixiv.re/"))
        self.assertEqual("https://i.pixiv.re/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg", result)

    def test_proxy_without_scheme(self):
        result = PixivHelper.apply_image_proxy(ORIGINAL_URL, self._config("i.pixiv.re"))
        self.assertEqual("https://i.pixiv.re/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg", result)

    def test_proxy_with_path_prefix(self):
        result = PixivHelper.apply_image_proxy(ORIGINAL_URL, self._config("https://example.com/proxy/i.pximg.net"))
        self.assertEqual("https://example.com/proxy/i.pximg.net/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg",
                         result)

    def test_query_is_preserved(self):
        result = PixivHelper.apply_image_proxy(ORIGINAL_URL + "?foo=bar", self._config("https://i.pixiv.re"))
        self.assertEqual("https://i.pixiv.re/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg?foo=bar", result)

    def test_host_comparison_is_case_insensitive(self):
        result = PixivHelper.apply_image_proxy("https://I.PXIMG.NET/img-original/x.jpg",
                                               self._config("https://i.pixiv.re"))
        self.assertEqual("https://i.pixiv.re/img-original/x.jpg", result)

    def test_other_hosts_are_untouched(self):
        urls = [
            "https://www.pixiv.net/artworks/123",
            "https://s.pximg.net/common/images/no_profile.png",
            "https://pixiv.pximg.net/fanbox/public/images/post/1/cover/x.jpeg",
            "https://i.pximg.net.example.com/img-original/x.jpg",
        ]
        for url in urls:
            self.assertEqual(url, PixivHelper.apply_image_proxy(url, self._config("https://i.pixiv.re")))

    def test_invalid_proxy_returns_original(self):
        for proxy in ("://", "https://"):
            self.assertEqual(ORIGINAL_URL, PixivHelper.apply_image_proxy(ORIGINAL_URL, self._config(proxy)))

    def test_explicit_proxy_argument(self):
        result = PixivHelper.apply_image_proxy(ORIGINAL_URL,
                                               self._config("https://ignored.example"),
                                               proxy_url="https://i.pixiv.re")
        self.assertEqual("https://i.pixiv.re/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg", result)

    def test_config_default_is_empty(self):
        self.assertEqual("", PixivConfig.PixivConfig().imageProxy)


class TestDownloadImageUsesProxy(unittest.TestCase):
    def test_download_image_rewrites_url(self):
        config = PixivConfig.PixivConfig()
        config.imageProxy = "https://i.pixiv.re"

        caller = mock.Mock()
        caller.__config__ = config
        caller.__dbManager__ = mock.Mock()
        caller.UTF8_FS = None
        caller.start_iv = False

        with tempfile.TemporaryDirectory() as temp_dir:
            caller.dfilename = os.path.join(temp_dir, 'downloaded.txt')
            filename = os.path.join(temp_dir, '12345678_p0.jpg')
            with mock.patch.object(PixivDownloadHandler,
                                   'perform_download',
                                   return_value=(0, filename)) as perform_mock:
                result = PixivDownloadHandler.download_image(caller,
                                                             ORIGINAL_URL,
                                                             filename,
                                                             "https://www.pixiv.net/artworks/1",
                                                             overwrite=True,
                                                             max_retry=0)

        self.assertEqual(PixivConstant.PIXIVUTIL_OK, result[0])
        self.assertEqual("https://i.pixiv.re/img-original/img/2024/01/01/00/00/00/12345678_p0.jpg",
                         perform_mock.call_args[0][0])


if __name__ == '__main__':
    unittest.main()
