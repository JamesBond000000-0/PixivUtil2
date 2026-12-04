# -*- coding: utf-8 -*-
"""Download the works listed in a PixivBatchDownloader bookmark JSON export.

PixivBatchDownloader can export a bookmark list as JSON.  This handler reads
one or more of those files and downloads every artwork (and, optionally,
every novel) it contains.

See model/PixivBookmarkJSON.py for the supported file format.
"""

import os

from colorama.ansi import Fore, Style

import common.PixivConstant as PixivConstant
import common.PixivHelper as PixivHelper
import handler.PixivImageHandler as PixivImageHandler
import handler.PixivNovelHandler as PixivNovelHandler
from common.PixivException import PixivException
from model.PixivBookmarkJSON import filter_bookmark_items, load_bookmark_json_files

_SKIP_RESULTS = (
    PixivConstant.PIXIVUTIL_SKIP_OLDER,
    PixivConstant.PIXIVUTIL_SKIP_BLACKLIST,
    PixivConstant.PIXIVUTIL_SKIP_DUPLICATE,
    PixivConstant.PIXIVUTIL_SKIP_LOCAL_LARGER,
    PixivConstant.PIXIVUTIL_SKIP_DUPLICATE_NO_WAIT,
    PixivConstant.PIXIVUTIL_SIZE_LIMIT_LARGER,
    PixivConstant.PIXIVUTIL_SIZE_LIMIT_SMALLER,
)


def process_bookmark_json(caller,
                          config,
                          json_files,
                          bookmark_tags=None,
                          include_illusts=True,
                          include_novels=True):
    """Download all works from the given PixivBatchDownloader export file(s).

    ``json_files`` may be a file, a directory, a wildcard, or a list of them.
    ``bookmark_tags`` optionally limits the download to works carrying one of
    the user's own bookmark tags.

    Returns a dict with the download statistics.
    """
    stats = {"found": 0,
             "downloaded": 0,
             "skipped": 0,
             "failed": 0,
             "novels": 0}

    if not include_illusts and not include_novels:
        PixivHelper.print_and_log("error", "Both illustrations and novels are excluded, nothing to download.")
        caller.ERROR_CODE = PixivException.OTHER_ERROR
        return stats

    items, failed_files = load_bookmark_json_files(json_files, deduplicate=True)
    if not items:
        if failed_files:
            PixivHelper.print_and_log("error", "No valid bookmark JSON file could be read.")
            if all(not os.path.exists(filename) for filename in failed_files):
                caller.ERROR_CODE = PixivException.FILE_NOT_EXISTS_OR_NO_PERMISSION
            else:
                caller.ERROR_CODE = PixivException.OTHER_ERROR
        else:
            PixivHelper.print_and_log("error", f"No bookmark found in: {json_files}")
            caller.ERROR_CODE = PixivException.FILE_NOT_EXISTS_OR_NO_PERMISSION
        return stats

    items = filter_bookmark_items(items,
                                  bookmark_tags=bookmark_tags,
                                  include_illusts=include_illusts,
                                  include_novels=include_novels)
    stats["found"] = len(items)

    if not items:
        PixivHelper.print_and_log("warn", "No bookmark matched the given filter(s).")
        return stats

    PixivHelper.print_and_log("info",
                              f"Found {len(items)} bookmark work(s) to process"
                              f"{' (filtered by bookmark tag: ' + ', '.join(bookmark_tags) + ')' if bookmark_tags else ''}.")

    total = len(items)
    for current, item in enumerate(items, start=1):
        prefix = f"[{current} of {total}] "
        label = "Novel" if item.is_novel else "Image"
        title = item.title if len(item.title) <= 60 else item.title[:57] + "..."
        title_suffix = f" - {title}" if title else ""
        msg = prefix + Fore.YELLOW + Style.NORMAL + f"Processing {label} Id: {item.id}{title_suffix}" + Style.RESET_ALL
        PixivHelper.print_and_log(None, msg)
        caller.set_console_title(f"{prefix}{label} Id: {item.id}")

        try:
            if item.is_novel:
                result = PixivNovelHandler.process_novel(caller,
                                                         config,
                                                         novel_id=item.id)
                stats["novels"] += 1
                if result is None:
                    # Older process_novel implementations returned None on success.
                    result = PixivConstant.PIXIVUTIL_OK
            else:
                result = PixivImageHandler.process_image(caller,
                                                         config,
                                                         artist=None,
                                                         image_id=item.id,
                                                         title_prefix=prefix)
        except KeyboardInterrupt:
            raise
        except BaseException as ex:
            stats["failed"] += 1
            caller.ERROR_CODE = getattr(ex, "errorCode", -1)
            PixivHelper.print_and_log("error", f"Failed to process {label.lower()} id {item.id}: {ex}")
            continue

        if result == PixivConstant.PIXIVUTIL_OK:
            stats["downloaded"] += 1
        elif result in _SKIP_RESULTS:
            stats["skipped"] += 1
        else:
            stats["failed"] += 1

        PixivHelper.wait(result, config)

    PixivHelper.print_and_log("info",
                              "Bookmark JSON download finished: "
                              f"{stats['downloaded']} downloaded, "
                              f"{stats['skipped']} skipped, "
                              f"{stats['failed']} failed "
                              f"({stats['novels']} novel(s)) of {stats['found']}.")
    if failed_files:
        PixivHelper.print_and_log("warn", f"Skipped {len(failed_files)} unreadable JSON file(s).")

    return stats
