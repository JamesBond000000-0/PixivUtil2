# -*- coding: utf-8 -*-
"""Parser for the bookmark list JSON exported by PixivBatchDownloader.

PixivBatchDownloader (https://github.com/xuejianxianzun/PixivBatchDownloader)
can export the bookmark list from the bookmark page.  The exported file is a
plain JSON array and every element looks like this:

    {
        "id": "123456789",
        "type": "illusts",              // "illusts" or "novels"
        "title": "work title",
        "aiType": 0,
        "AIWork": "No",
        "xRestrict": "All ages",
        "createDate": "2024-01-01T00:00:00+09:00",
        "userId": "12345",
        "userName": "artist name",
        "tags": ["tag1", "tag2"],
        "bookmarkTags": ["my bookmark tag"],
        "bookmarkId": "999",
        "bookmarkRestrict": "public",   // or "private"
        "restrict": false
    }

When a user has a lot of bookmarks the export is split into several files, so
this module can load and merge multiple files.  Parsing is intentionally
tolerant: only the work id is strictly required, unknown/malformed rows are
skipped with a warning instead of aborting the whole import, and works which
were deleted at export time are still returned (the downloader will report
them as unavailable).
"""

import glob
import json
import os

import common.PixivHelper as PixivHelper
from common.PixivException import PixivException

TYPE_ILLUST = "illust"
TYPE_NOVEL = "novel"

# Keys which may carry the work id.  PixivBatchDownloader uses "id", the
# other names make it possible to reuse this parser for similarly shaped data.
_ID_KEYS = ("id", "illustId", "illust_id", "novelId", "novel_id", "workId")


class PixivBookmarkJSONItem(object):
    """One work from a PixivBatchDownloader bookmark export."""

    def __init__(self,
                 item_id,
                 item_type=TYPE_ILLUST,
                 title="",
                 user_id=None,
                 user_name="",
                 tags=None,
                 bookmark_tags=None,
                 bookmark_restrict="public",
                 source_file=None):
        self.id = int(item_id)
        self.type = item_type
        self.title = str(title) if title is not None else ""
        self.user_id = user_id
        self.user_name = str(user_name) if user_name is not None else ""
        self.tags = list(tags) if tags else []
        self.bookmark_tags = list(bookmark_tags) if bookmark_tags else []
        self.bookmark_restrict = bookmark_restrict or "public"
        self.source_file = source_file

    @property
    def is_novel(self):
        return self.type == TYPE_NOVEL

    @property
    def is_private(self):
        return str(self.bookmark_restrict).lower() == "private"

    def __repr__(self):
        return "(id:{0}, type:{1}, title:'{2}')".format(self.id, self.type, self.title)


def normalize_type(value, has_novel_id=False):
    """Convert a PixivBatchDownloader type into TYPE_ILLUST/TYPE_NOVEL.

    Returns None for a type which cannot be downloaded by PixivUtil2.
    """
    if value is None or str(value).strip() == "":
        return TYPE_NOVEL if has_novel_id else TYPE_ILLUST

    value = str(value).strip().lower()
    if value.startswith("novel"):
        return TYPE_NOVEL
    if value.startswith("illust") or value in ("manga", "ugoira", "image"):
        return TYPE_ILLUST
    return None


def _to_string_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple, set)):
        return []
    return [str(v) for v in value if v is not None and str(v) != ""]


def _extract_id(raw):
    for key in _ID_KEYS:
        if key in raw and raw[key] is not None and str(raw[key]).strip() != "":
            return str(raw[key]).strip(), key.endswith(("novelId", "novel_id"))
    return None, False


def parse_bookmark_json(data,
                        source_file=None,
                        deduplicate=False):
    """Parse already loaded JSON data into a list of PixivBookmarkJSONItem.

    ``data`` normally is the top level array written by PixivBatchDownloader.
    A dict with an "items"/"bookmarks" array is accepted as well, in case the
    export format gains a wrapper in the future.
    """
    if isinstance(data, dict):
        for key in ("items", "bookmarks", "body"):
            if key in data and isinstance(data[key], list):
                data = data[key]
                break
        else:
            data = None

    if not isinstance(data, list):
        filename = f" in {source_file}" if source_file else ""
        raise PixivException(f"Unsupported bookmark JSON structure{filename}: expected an array of works.",
                             errorCode=PixivException.OTHER_ERROR)

    items = []
    seen = set()
    skipped = 0
    for index, raw in enumerate(data, start=1):
        if not isinstance(raw, dict):
            skipped += 1
            PixivHelper.print_and_log("warn", f"Skipping bookmark entry #{index} in {source_file or 'JSON'}: not an object.")
            continue

        raw_id, has_novel_id = _extract_id(raw)
        if raw_id is None or not raw_id.isdigit():
            skipped += 1
            PixivHelper.print_and_log("warn", f"Skipping bookmark entry #{index} in {source_file or 'JSON'}: missing/invalid id.")
            continue

        item_type = normalize_type(raw.get("type"), has_novel_id=has_novel_id)
        if item_type is None:
            skipped += 1
            PixivHelper.print_and_log("warn",
                                      f"Skipping bookmark entry #{index} (id={raw_id}) in {source_file or 'JSON'}: "
                                      f"unsupported type '{raw.get('type')}'.")
            continue

        item_id = int(raw_id)
        key = (item_type, item_id)
        if deduplicate and key in seen:
            continue
        seen.add(key)

        restrict = raw.get("bookmarkRestrict")
        if restrict is None:
            restrict = raw.get("restrict")
        if isinstance(restrict, bool):
            bookmark_restrict = "private" if restrict else "public"
        elif restrict is None:
            bookmark_restrict = "public"
        else:
            bookmark_restrict = str(restrict)

        user_id = raw.get("userId")
        if isinstance(user_id, str) and user_id.isdigit():
            user_id = int(user_id)

        items.append(PixivBookmarkJSONItem(item_id,
                                           item_type=item_type,
                                           title=raw.get("title") or "",
                                           user_id=user_id,
                                           user_name=raw.get("userName") or "",
                                           tags=_to_string_list(raw.get("tags")),
                                           bookmark_tags=_to_string_list(raw.get("bookmarkTags")),
                                           bookmark_restrict=bookmark_restrict,
                                           source_file=source_file))

    if skipped > 0:
        PixivHelper.print_and_log("warn",
                                  f"Skipped {skipped} invalid bookmark entr{'y' if skipped == 1 else 'ies'} in {source_file or 'JSON'}.")
    return items


def load_bookmark_json_file(filename, deduplicate=False):
    """Load a single PixivBatchDownloader bookmark export file."""
    if not os.path.exists(filename):
        raise PixivException(f"Bookmark JSON file doesn't exist or no permission to read: {filename}",
                             errorCode=PixivException.FILE_NOT_EXISTS_OR_NO_PERMISSION)

    try:
        reader = PixivHelper.open_text_file(filename)
        try:
            data = json.load(reader)
        finally:
            reader.close()
    except ValueError as ex:
        # json.JSONDecodeError is a subclass of ValueError.
        raise PixivException(f"Invalid bookmark JSON in {filename}: {ex}",
                             errorCode=PixivException.OTHER_ERROR)
    except (IOError, OSError) as ex:
        raise PixivException(f"Cannot read bookmark JSON file {filename}: {ex}",
                             errorCode=PixivException.FILE_NOT_EXISTS_OR_NO_PERMISSION)

    return parse_bookmark_json(data, source_file=filename, deduplicate=deduplicate)


def resolve_bookmark_json_files(paths):
    """Expand directories and wildcards into a list of JSON file paths.

    ``paths`` may be a single path or an iterable of paths.  A directory is
    expanded to all of its ``*.json`` files, which makes it easy to point at
    the download folder when PixivBatchDownloader split the export into
    several files.
    """
    if isinstance(paths, (str, os.PathLike)):
        paths = [paths]

    result = []
    seen = set()
    for path in paths:
        if path is None:
            continue
        path = os.path.expanduser(str(path).strip())
        if path == "":
            continue

        if os.path.isdir(path):
            candidates = sorted(glob.glob(os.path.join(path, "*.json")))
            if not candidates:
                PixivHelper.print_and_log("warn", f"No JSON file found in directory: {path}")
        elif os.path.exists(path):
            # Check this before glob.has_magic(), a real file name may contain
            # characters such as "[" which glob would treat as a pattern.
            candidates = [path]
        elif glob.has_magic(path):
            candidates = sorted(glob.glob(path))
            if not candidates:
                PixivHelper.print_and_log("warn", f"No file matched: {path}")
        else:
            candidates = [path]

        for candidate in candidates:
            absolute = os.path.abspath(candidate)
            if absolute in seen:
                continue
            seen.add(absolute)
            result.append(absolute)

    return result


def load_bookmark_json_files(paths, deduplicate=True):
    """Load and merge one or more bookmark export files.

    Unreadable/invalid files are logged and skipped so that a stray JSON file
    in a folder does not stop the whole download.  Returns
    ``(items, failed_files)``.
    """
    items = []
    failed_files = []
    for filename in resolve_bookmark_json_files(paths):
        try:
            items.extend(load_bookmark_json_file(filename, deduplicate=False))
        except PixivException as ex:
            failed_files.append(filename)
            PixivHelper.print_and_log("error", ex.message)

    if deduplicate:
        unique_items = []
        seen = set()
        for item in items:
            key = (item.type, item.id)
            if key in seen:
                continue
            seen.add(key)
            unique_items.append(item)
        items = unique_items

    return items, failed_files


def filter_bookmark_items(items,
                          bookmark_tags=None,
                          include_illusts=True,
                          include_novels=True):
    """Filter parsed items by type and by the user's own bookmark tags."""
    if bookmark_tags:
        wanted_tags = {tag.strip().lower() for tag in bookmark_tags if tag and tag.strip()}
    else:
        wanted_tags = set()

    result = []
    for item in items:
        if item.is_novel:
            if not include_novels:
                continue
        elif not include_illusts:
            continue

        if wanted_tags:
            item_tags = {tag.strip().lower() for tag in item.bookmark_tags if tag.strip()}
            if not item_tags.intersection(wanted_tags):
                continue
        result.append(item)
    return result
