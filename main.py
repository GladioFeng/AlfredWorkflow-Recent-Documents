#!/usr/bin/python
# -*- coding: UTF-8 -*-

# ~/Library/Application Support/com.apple.sharedfilelist/
# https://www.mac4n6.com/blog/2017/10/17/script-update-for-macmrupy-v13-new-1013-sfl2-mru-files

from __future__ import print_function

import os
import re
import sys
import json
import time
import stat
import plistlib
import ccl_bplist
from mac_alias import Bookmark
from xml.parsers.expat import ExpatError
try:
    from urllib import unquote  # Python 2.X
    from urlparse import urlsplit
except ImportError:
    from urllib.parse import unquote, urlsplit  # Python 3+


def BLOBParser_human(blob):
    # http://mac-alias.readthedocs.io/en/latest/bookmark_fmt.html
    try:
        b = Bookmark.from_bytes(blob)
        return "/" + u"/".join(b.get(0x1004, default=None))
    except Exception as e:
        print(e, file=sys.stderr)


# for 10.13
def ParseSFL2(MRUFile):
    itemsLinkList = []
    try:
        with open(MRUFile, "rb") as plistfile:
            plist = ccl_bplist.load(plistfile)
        plist_objects = ccl_bplist.deserialise_NsKeyedArchiver(
            plist, parse_whole_structure=True)
        if plist_objects["root"]["NS.keys"][0] == "items":
            for item in plist_objects["root"]["NS.objects"][0]["NS.objects"]:
                attributes = dict(zip(item["NS.keys"], item["NS.objects"]))
                # print(attributes["Bookmark"].decode("iso-8859-1"))
                if "Bookmark" in attributes:
                    if isinstance(attributes["Bookmark"], str):
                        itemLink = BLOBParser_human(attributes["Bookmark"])
                    elif isinstance(attributes["Bookmark"], bytes):
                        itemLink = BLOBParser_human(attributes["Bookmark"])
                    else:
                        itemLink = BLOBParser_human(attributes["Bookmark"]['NS.data'])
                    # print(itemLink)
                    itemsLinkList.append(itemLink)
            return itemsLinkList
    except Exception as e:
        print("#ERROR:", e, file=sys.stderr)


# for 10.11, 10.12
def ParseSFL(MRUFile):
    itemsLinkList = []
    try:
        with open(MRUFile, "rb") as plistfile:
            plist = ccl_bplist.load(plistfile)
        plist_objects = ccl_bplist.deserialise_NsKeyedArchiver(
            plist, parse_whole_structure=True)
        if plist_objects["root"]["NS.keys"][2] == "items":
            items = plist_objects["root"]["NS.objects"][2]["NS.objects"]
            for n, item in enumerate(items):
                # item["URL"]['NS.relative'] file:///xxx/xxx/xxx
                filePath = item["URL"]['NS.relative'][7:]
                # /xxx/xxx/xxx/ the last "/" make basename func not work
                if filePath[-1] == '/':
                    filePath = filePath[:-1]
                itemsLinkList.append(filePath)
            return itemsLinkList
    except Exception as e:
        print(e, file=sys.stderr)


# for Finder
def ParseFinderPlist(MRUFile):
    itemsLinkList = []
    try:
        with open(MRUFile, "rb") as plistfile:
            plist = ccl_bplist.load(plistfile)
        for item in plist["FXRecentFolders"]:
            if "file-bookmark" in item:
                blob = item["file-bookmark"]
            elif "file-data" in item:
                blob = item["file-data"]["_CFURLAliasData"]
            else:
                continue
            itemLink = BLOBParser_human(blob)
            # exclude / path
            if itemLink == "/":
                continue
            itemsLinkList.append(itemLink)
        return itemsLinkList
    except Exception as e:
        print(e, file=sys.stderr)


# for Sublime Text 3
def ParseSublimeText3Session(sessionFile):
    with open(sys.argv[1]) as ff:
        jsonObj = json.load(ff)
    itemsLinkList = jsonObj["settings"]["new_window_settings"]["file_history"][0:15]
    return itemsLinkList


# deprecated
def ParseMSOffice2016Plist(MRUFile):
    itemsLinkList = []
    try:
        plistfile = plistlib.readPlist(MRUFile)
        for item in plistfile:
            itemsLinkList.append(unquote(item[7:]).decode('utf8'))
        return itemsLinkList
    except Exception as e:
        # When read binary property list
        # xml.parsers.expat.ExpatError: not well-formed (invalid token)
        print(e)


# deprecated
def ParseMSOffice2019Plist(MRUFile):
    itemsLinkList = []
    try:
        with open(MRUFile, "rb") as plistfile:
            plist = ccl_bplist.load(plistfile)
            itemsLinkList = [unquote(item[7:].encode("utf8")) for item in plist.keys()]
        return itemsLinkList
    except Exception as e:
        # When read xml property list
        # ccl_bplist.BplistError: Bad file header
        print(e)


def ParseMSOfficePlist(MRUFile):
    with open(MRUFile, "rb") as plistfile:
        if sys.version_info[0] == 3:
            records = plistlib.load(plistfile)
        else:
            try:
                records = ccl_bplist.load(plistfile)
            except ccl_bplist.BplistError:
                records = plistlib.readPlist(MRUFile)

    if not isinstance(records, (dict, list)):
        raise ValueError("Unexpected Office recent-documents plist")

    paths = []
    for record in records:
        if not isinstance(record, (str, type(u""))):
            continue
        try:
            url = urlsplit(record)
        except ValueError:
            continue
        if url.scheme != "file" or url.netloc not in ("", "localhost"):
            continue
        if sys.version_info[0] == 2:
            path = unquote(url.path.encode("utf-8")).decode("utf-8")
        else:
            path = unquote(url.path)
        if os.path.isabs(path):
            paths.append(path)
    return paths


def checked_items(paths):
    # 文件按设备和 inode 排除，兼容链接；目录按路径边界排除。
    excluded = set()
    for path in os.getenv("ExcludedFiles", "").split(":"):
        if not path:
            continue
        try:
            info = os.stat(os.path.expanduser(path))
        except (OSError, ValueError, UnicodeError):
            continue
        if stat.S_ISREG(info.st_mode):
            excluded.add((info.st_dev, info.st_ino))
    folders = []
    for path in os.getenv("ExcludedFolders", "").split(":"):
        if not path:
            continue
        path = os.path.expanduser(path)
        if os.path.isdir(path):
            folders.append(os.path.join(path, ""))
    seen = set()
    for path in paths:
        if not path or path in seen:
            continue
        seen.add(path)
        if folders and os.path.join(path, "").startswith(tuple(folders)):
            continue
        try:
            info = os.stat(path)
        except (OSError, ValueError, UnicodeError):
            continue
        if (info.st_dev, info.st_ino) not in excluded:
            yield path, info.st_mtime


# 仅使用原词表的首个无声调读音，首次遇到汉字才加载。
_readings = None


def convert2Pinyin(filename):
    def c2p(match):
        global _readings
        if _readings is None:
            table = os.path.join(os.path.dirname(__file__), "pinyin", "Mandarin.dat")
            with open(table, "rb") as source:
                _readings = dict(line.split(b"\t", 1) for line in source.read().splitlines())
        words = []
        for char in match.group():
            raw = _readings.get(("%X" % ord(char)).encode("ascii"))
            words.append(raw.split()[0][:-1].lower().decode("utf8") if raw else char)
        return " " + " ".join(words) + " "
    return re.sub(u'[\u4e00-\u9fff]+', c2p, filename)


if __name__ == '__main__':
    allItemsLinkList = []
    for filePath in sys.argv[1:]:
        if filePath.endswith((".sfl2", ".sfl3")):
            if __debug__: print("#FileType:", os.path.splitext(filePath)[1]) # noqa
            itemsLinkList = ParseSFL2(filePath)
        elif filePath.endswith(".sfl"):
            if __debug__: print("#FileType: sfl") # noqa
            itemsLinkList = ParseSFL(filePath)
        elif filePath.endswith("com.apple.finder.plist"):
            if __debug__: print("#FileType: com.apple.finder.plist") # noqa
            itemsLinkList = ParseFinderPlist(filePath)
        elif filePath.endswith(".securebookmarks.plist"):
            if __debug__: print("#FileType: .securebookmarks.plist") # noqa
            try:
                itemsLinkList = ParseMSOfficePlist(filePath)
            except (IOError, ValueError, ExpatError) as e:
                print("#ERROR:", e, file=sys.stderr)
                continue
        elif filePath.endswith(".sublime_session"):
            if __debug__: print("#FileType: sublime_session") # noqa
            itemsLinkList = ParseSublimeText3Session(filePath)
        else:
            continue
        allItemsLinkList.extend(itemsLinkList or [])

    # use current app to open recent documents of current app
    currentAppPath = os.getenv("currentAppPath")
    if currentAppPath:
        result = {"variables": {"currentAppPath": currentAppPath}, "items": []}
    else:
        result = {"items": []}

    for item, modifiedTimeSecNum in checked_items(allItemsLinkList):
        modifiedTime = time.strftime("%m-%d %H:%M", time.localtime(modifiedTimeSecNum))
        filename = os.path.basename(item)
        temp = {
            "type": "file",
            "title": filename,
            "autocomplete": filename,
            # replace "." with space for searching filename extension
            "match": filename.replace('.', ' ') + " " + convert2Pinyin(filename),
            "icon": {"type": "fileicon", "path": item},
            "subtitle": u"❖" + modifiedTime + u"  ❥" + item.replace(os.environ["HOME"], "~"),
            "arg": item
        }
        result['items'].append(temp)
    if result['items']:
        print(json.dumps(result))
    else:
        # when result list is empty
        print('{"items": [{"title": "None Recent Record","subtitle": "(*´･д･)?"}]}')
