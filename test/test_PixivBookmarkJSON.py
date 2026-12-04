#!C:/Python37-32/python
# -*- coding: UTF-8 -*-

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import common.PixivConstant as PixivConstant

PixivConstant.PIXIVUTIL_LOG_FILE = 'pixivutil.test.log'

from common.PixivException import PixivException  # noqa: E402
import handler.PixivBookmarkJSONHandler as PixivBookmarkJSONHandler  # noqa: E402
from model.PixivBookmarkJSON import (TYPE_ILLUST, TYPE_NOVEL,  # noqa: E402
                                     PixivBookmarkJSONItem,
                                     filter_bookmark_items,
                                     load_bookmark_json_file,
                                     load_bookmark_json_files,
                                     normalize_type,
                                     parse_bookmark_json,
                                     resolve_bookmark_json_files)

FIXTURE = os.path.join('.', 'test_data', 'pbd-bookmark-export.json')


class TestPixivBookmarkJSONParsing(unittest.TestCase):
    def test_parse_export_fixture(self):
        with open(FIXTURE, encoding='utf-8') as f:
            fixture_data = json.load(f)
        items = parse_bookmark_json(fixture_data,
                                    source_file=FIXTURE)
        self.assertEqual(3, len(items))

        illust = items[0]
        self.assertEqual(120023781, illust.id)
        self.assertEqual(TYPE_ILLUST, illust.type)
        self.assertFalse(illust.is_novel)
        self.assertEqual("夕暮れの街", illust.title)
        self.assertEqual(12345, illust.user_id)
        self.assertEqual(["original", "landscape"], illust.tags)
        self.assertEqual(["favorite", "wallpaper"], illust.bookmark_tags)
        self.assertFalse(illust.is_private)

        private_item = items[1]
        self.assertTrue(private_item.is_private)

        novel = items[2]
        self.assertEqual(54321, novel.id)
        self.assertEqual(TYPE_NOVEL, novel.type)
        self.assertTrue(novel.is_novel)

    def test_parse_skips_malformed_entries(self):
        data = [
            {"id": "1", "type": "illusts"},
            "not an object",
            {"type": "illusts"},
            {"id": "not-a-number", "type": "illusts"},
            {"id": "2", "type": "collections"},
            {"id": "3", "type": "illusts"},
        ]
        items = parse_bookmark_json(data)
        self.assertEqual([1, 3], [item.id for item in items])

    def test_parse_defaults_type_to_illust(self):
        items = parse_bookmark_json([{"id": "42"}])
        self.assertEqual(1, len(items))
        self.assertEqual(TYPE_ILLUST, items[0].type)

    def test_parse_prefers_novel_when_novel_id_used(self):
        items = parse_bookmark_json([{"novelId": "99"}])
        self.assertEqual(1, len(items))
        self.assertEqual(TYPE_NOVEL, items[0].type)

    def test_parse_accepts_dictionary_wrapper(self):
        items = parse_bookmark_json({"items": [{"id": "7", "type": "illusts"}]})
        self.assertEqual(1, len(items))
        self.assertEqual(7, items[0].id)

    def test_parse_rejects_non_list(self):
        with self.assertRaises(PixivException):
            parse_bookmark_json({"unexpected": True})

    def test_parse_deduplicates_when_requested(self):
        data = [
            {"id": "1", "type": "illusts"},
            {"id": "1", "type": "illusts"},
            {"id": "1", "type": "novels"},
        ]
        self.assertEqual(3, len(parse_bookmark_json(data, deduplicate=False)))
        deduplicated = parse_bookmark_json(data, deduplicate=True)
        self.assertEqual([(TYPE_ILLUST, 1), (TYPE_NOVEL, 1)],
                         [(item.type, item.id) for item in deduplicated])

    def test_normalize_type(self):
        self.assertEqual(TYPE_ILLUST, normalize_type("illusts"))
        self.assertEqual(TYPE_ILLUST, normalize_type("illust"))
        self.assertEqual(TYPE_NOVEL, normalize_type("novels"))
        self.assertEqual(TYPE_NOVEL, normalize_type(None, has_novel_id=True))
        self.assertEqual(TYPE_ILLUST, normalize_type(None))
        self.assertIsNone(normalize_type("collections"))

    def test_restrict_boolean_is_supported(self):
        items = parse_bookmark_json([{"id": "1", "type": "illusts", "restrict": True}])
        self.assertTrue(items[0].is_private)


class TestPixivBookmarkJSONFiltering(unittest.TestCase):
    def setUp(self):
        self.items = [
            PixivBookmarkJSONItem(1, TYPE_ILLUST, bookmark_tags=["Favorite"]),
            PixivBookmarkJSONItem(2, TYPE_ILLUST, bookmark_tags=["wallpaper"]),
            PixivBookmarkJSONItem(3, TYPE_ILLUST, bookmark_tags=[]),
            PixivBookmarkJSONItem(4, TYPE_NOVEL, bookmark_tags=["favorite"]),
        ]

    def test_filter_by_bookmark_tag_is_case_insensitive(self):
        result = filter_bookmark_items(self.items, bookmark_tags=["favorite"])
        self.assertEqual([1, 4], [item.id for item in result])

    def test_filter_by_multiple_bookmark_tags(self):
        result = filter_bookmark_items(self.items, bookmark_tags=["favorite", "wallpaper"])
        self.assertEqual([1, 2, 4], [item.id for item in result])

    def test_filter_excludes_items_without_bookmark_tags(self):
        result = filter_bookmark_items(self.items, bookmark_tags=["wallpaper"])
        self.assertEqual([2], [item.id for item in result])

    def test_filter_by_type(self):
        self.assertEqual([1, 2, 3],
                         [item.id for item in filter_bookmark_items(self.items, include_novels=False)])
        self.assertEqual([4],
                         [item.id for item in filter_bookmark_items(self.items, include_illusts=False)])

    def test_no_filter_returns_everything(self):
        self.assertEqual(4, len(filter_bookmark_items(self.items)))


class TestPixivBookmarkJSONFiles(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix='pixivutil_pbd_test_')

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _write_json(self, filename, data):
        path = os.path.join(self.temp_dir, filename)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        return path

    def test_resolve_directory_and_glob(self):
        first = self._write_json('Bookmark list-total 1-part1.json', [])
        second = self._write_json('Bookmark list-total 1-part2.json', [])
        open(os.path.join(self.temp_dir, 'notes.txt'), 'w').close()

        resolved = resolve_bookmark_json_files(self.temp_dir)
        self.assertEqual([os.path.abspath(first), os.path.abspath(second)], resolved)

        globbed = resolve_bookmark_json_files(os.path.join(self.temp_dir, '*part2.json'))
        self.assertEqual([os.path.abspath(second)], globbed)

    def test_resolve_file_name_with_bracket(self):
        path = self._write_json('bookmark [2024].json', [])
        self.assertEqual([os.path.abspath(path)], resolve_bookmark_json_files(path))

    def test_load_merges_files_and_deduplicates(self):
        first = self._write_json('one.json', [{"id": "1", "type": "illusts"},
                                              {"id": "2", "type": "novels"}])
        second = self._write_json('two.json', [{"id": "2", "type": "novels"},
                                               {"id": "1", "type": "illusts"},
                                               {"id": "3", "type": "illusts"}])

        items, failed = load_bookmark_json_files([first, second])
        self.assertEqual([], failed)
        self.assertEqual([(TYPE_ILLUST, 1), (TYPE_NOVEL, 2), (TYPE_ILLUST, 3)],
                         [(item.type, item.id) for item in items])

    def test_load_skips_invalid_file_in_directory(self):
        valid = self._write_json('valid.json', [{"id": "1", "type": "illusts"}])
        invalid = os.path.join(self.temp_dir, 'invalid.json')
        with open(invalid, 'w', encoding='utf-8') as f:
            f.write('{not json')

        items, failed = load_bookmark_json_files(self.temp_dir)
        self.assertEqual(1, len(items))
        self.assertEqual([os.path.abspath(invalid)], failed)
        self.assertIn(os.path.abspath(valid), [item.source_file for item in items])

    def test_load_invalid_json_raises(self):
        invalid = os.path.join(self.temp_dir, 'invalid.json')
        with open(invalid, 'w', encoding='utf-8') as f:
            f.write('{not json')
        with self.assertRaises(PixivException):
            load_bookmark_json_file(invalid)

    def test_missing_file_raises(self):
        with self.assertRaises(PixivException):
            load_bookmark_json_file(os.path.join(self.temp_dir, 'missing.json'))


class TestProcessBookmarkJSON(unittest.TestCase):
    def setUp(self):
        self.caller = mock.Mock()
        self.caller.__errorList__ = []
        self.config = mock.Mock()
        self.config.downloadDelay = 0

    def _run(self, **kwargs):
        with mock.patch.object(PixivBookmarkJSONHandler.PixivImageHandler,
                               'process_image',
                               return_value=PixivConstant.PIXIVUTIL_OK) as image_mock, \
             mock.patch.object(PixivBookmarkJSONHandler.PixivNovelHandler,
                               'process_novel',
                               return_value=PixivConstant.PIXIVUTIL_OK) as novel_mock:
            stats = PixivBookmarkJSONHandler.process_bookmark_json(self.caller,
                                                                   self.config,
                                                                   FIXTURE,
                                                                   **kwargs)
        return stats, image_mock, novel_mock

    def test_dispatches_illusts_and_novels(self):
        stats, image_mock, novel_mock = self._run()
        self.assertEqual(3, stats['found'])
        self.assertEqual(3, stats['downloaded'])
        self.assertEqual(1, stats['novels'])
        self.assertEqual([120023781, 18888],
                         [call.kwargs['image_id'] for call in image_mock.call_args_list])
        novel_mock.assert_called_once()
        self.assertEqual(54321, novel_mock.call_args.kwargs['novel_id'])

    def test_bookmark_tag_filter(self):
        stats, image_mock, novel_mock = self._run(bookmark_tags=['favorite'])
        self.assertEqual(1, stats['found'])
        image_mock.assert_called_once()
        self.assertEqual(120023781, image_mock.call_args.kwargs['image_id'])
        novel_mock.assert_not_called()

    def test_skip_novels(self):
        stats, image_mock, novel_mock = self._run(include_novels=False)
        self.assertEqual(2, stats['found'])
        self.assertEqual(0, stats['novels'])
        novel_mock.assert_not_called()

    def test_failed_image_is_counted(self):
        with mock.patch.object(PixivBookmarkJSONHandler.PixivImageHandler,
                               'process_image',
                               return_value=PixivConstant.PIXIVUTIL_NOT_OK) as image_mock, \
             mock.patch.object(PixivBookmarkJSONHandler.PixivNovelHandler,
                               'process_novel',
                               return_value=PixivConstant.PIXIVUTIL_OK):
            stats = PixivBookmarkJSONHandler.process_bookmark_json(self.caller,
                                                                   self.config,
                                                                   FIXTURE)
        self.assertEqual(2, image_mock.call_count)
        self.assertEqual(2, stats['failed'])
        self.assertEqual(1, stats['downloaded'])

    def test_skipped_novel_is_counted(self):
        with mock.patch.object(PixivBookmarkJSONHandler.PixivImageHandler,
                               'process_image',
                               return_value=PixivConstant.PIXIVUTIL_OK), \
             mock.patch.object(PixivBookmarkJSONHandler.PixivNovelHandler,
                               'process_novel',
                               return_value=PixivConstant.PIXIVUTIL_SKIP_DUPLICATE_NO_WAIT):
            stats = PixivBookmarkJSONHandler.process_bookmark_json(self.caller,
                                                                   self.config,
                                                                   FIXTURE)
        self.assertEqual(2, stats['downloaded'])
        self.assertEqual(1, stats['skipped'])
        self.assertEqual(1, stats['novels'])

    def test_missing_file_sets_error(self):
        stats = PixivBookmarkJSONHandler.process_bookmark_json(self.caller,
                                                               self.config,
                                                               './test_data/does-not-exist.json')
        self.assertEqual(0, stats['found'])
        self.assertEqual(PixivException.FILE_NOT_EXISTS_OR_NO_PERMISSION,
                         self.caller.ERROR_CODE)


if __name__ == '__main__':
    unittest.main()
